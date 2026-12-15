"""SiC traction inverter thermal model (disclosed constants).

Vehicle / profile (simulated):
  mass m, 0 -> v_max in t_acc seconds, aero drag; P_mech = F v.
  Phase current (SVM approximation, disclosed):
      I_q_rms = P_mech / (1.5 * Vdc * m_mod)
Per-switch losses (one of 6 switches, disclosed simplifications):
  Vce(T, I)  = V0 * (1 + A_T*(T-25)) + r(T) * I
  r(T)       = r25 * (1 + B_T*(T-25))          (Rds(on) tempco)
  P_cond     = 0.5 * I_rms * Vce(T_j, I_rms)    (avg duty 1/2)
  P_sw       = f_sw * k_sw * (1 + C_T*(T-25)) * Vdc * I_pk / pi
Foster network (junction -> case), stages i=1..N:
  C_i dT_i/dt = P (i=1) + (T_{i-1}-T_i)/R_i - (T_i - T_{i+1})/R_{i+1}
  T_0 = T_ambient for the chain reference; case = last stage.
Exact ZOH update per step dt:
  T_{k+1} = expm(A dt) T_k + A^{-1}(expm(A dt) - I) B P_k
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.linalg import expm

# ---- disclosed vehicle / drive constants (simulated) ----
M_VEH = 1800.0          # kg
CD_A = 0.65             # m^2 effective aero area
RHO = 1.225             # kg/m^3
G = 9.81
CRR = 0.012
VDC = 800.0             # V DC bus (800 V platform)
F_SW = 10e3             # Hz switching frequency
M_MOD = 0.8             # modulation index
V0 = 1.2                # V SiC Vce knee at 25 C
R25 = 0.008             # ohm Rds(on) at 25 C
A_T = 0.004             # 1/K Vce tempco
B_T = 0.005             # 1/K Rds(on) tempco
C_T = 0.006             # 1/K switching tempco
K_SW = 0.5e-6           # J per (V*A) scaled switching energy factor
T_AMB = 40.0            # C coolant/ambient

# ---- disclosed Foster network (4 stages, junction->case) ----
R_FOSTER = np.array([0.004, 0.006, 0.008, 0.012])   # K/W per stage, sum 0.03
C_FOSTER = np.array([0.002, 0.010, 0.050, 20.0])     # J/K per stage


@dataclass
class Params:
    t_acc: float = 12.0        # s, 0 -> v_max
    v_max: float = 33.3        # m/s (~120 km/h)
    t_total: float = 20.0      # s simulated
    dt: float = 0.01           # s solver step
    r_foster: np.ndarray = field(default_factory=lambda: R_FOSTER.copy())
    c_foster: np.ndarray = field(default_factory=lambda: C_FOSTER.copy())
    t_amb: float = T_AMB


def acceleration_profile(p: Params):
    """Speed, force, mechanical power arrays over the profile."""
    n = int(round(p.t_total / p.dt)) + 1
    t = np.arange(n) * p.dt
    v = np.minimum(p.v_max * np.minimum(t, p.t_acc) / p.t_acc, p.v_max)
    a = np.where(t < p.t_acc, p.v_max / p.t_acc, 0.0)
    f = M_VEH * a + 0.5 * RHO * CD_A * v ** 2 + CRR * M_VEH * G
    p_mech = f * v
    return t, v, f, p_mech


def phase_current(p_mech: np.ndarray, vdc: float = VDC,
                  m_mod: float = M_MOD) -> np.ndarray:
    """SVM approximation: I_q_rms = P / (1.5 Vdc m)."""
    return np.maximum(p_mech, 0.0) / (1.5 * vdc * m_mod)


def r_ds_on(t_j: float, r25: float = R25, b_t: float = B_T) -> float:
    return r25 * (1.0 + b_t * (t_j - 25.0))


def v_ce(t_j: float, i_rms: float, v0: float = V0, a_t: float = A_T) -> float:
    return v0 * (1.0 + a_t * (t_j - 25.0)) + r_ds_on(t_j) * i_rms


def p_cond(t_j: float, i_rms: float) -> float:
    """Average conduction loss of one switch (duty 1/2)."""
    return 0.5 * i_rms * v_ce(t_j, i_rms)


def p_sw(t_j: float, i_pk: float, vdc: float = VDC, f_sw: float = F_SW,
         k_sw: float = K_SW, c_t: float = C_T) -> float:
    """Average switching loss of one switch."""
    e_sw = k_sw * (1.0 + c_t * (t_j - 25.0)) * vdc * i_pk / np.pi
    return f_sw * e_sw


def p_module(t_j: float, i_rms: float) -> float:
    """Total loss of one inverter module (one switch leg, 2 devices share):
    per-switch cond + sw x 2 devices."""
    i_pk = i_rms * np.sqrt(2.0)
    return 2.0 * (p_cond(t_j, i_rms) + p_sw(t_j, i_pk))


def foster_matrices(r: np.ndarray, c: np.ndarray) -> tuple:
    """State-space A, B for the Foster chain; state x = stage temps above
    ambient.  Heat flows stage i-1 -> i -> i+1 through R_i; the last stage
    sinks to ambient through R_{n-1}; power P enters stage 0.
      C_i dT_i/dt = (T_{i-1}-T_i)/R_{i-1} - (T_i-T_{i+1})/R_i  (+P at i=0)
    All rows except the first sum to zero (conservative chain)."""
    n = len(r)
    a = np.zeros((n, n))
    b = np.zeros(n)
    b[0] = 1.0
    for i in range(n):
        if i > 0:
            a[i, i - 1] += 1.0 / r[i - 1]
            a[i, i] -= 1.0 / r[i - 1]
        if i < n - 1:
            a[i, i + 1] += 1.0 / r[i]
            a[i, i] -= 1.0 / r[i]
        else:
            a[i, i] -= 1.0 / r[i]      # sink to ambient
    a = a / c[:, None]
    b = b / c
    return a, b


def step_response_exact(p: Params, power: float, t_end: float | None = None):
    """Exact ZOH step response of the Foster network to constant power."""
    a, b = foster_matrices(p.r_foster, p.c_foster)
    n = int(round((t_end if t_end is not None else p.t_total) / p.dt)) + 1
    ad = expm(a * p.dt)
    ainv = np.linalg.inv(a)
    gain = ainv @ (ad - np.eye(len(a))) @ b
    x = np.zeros(len(a))
    ts = [0.0]
    xs = [x.copy()]
    for _ in range(n - 1):
        x = ad @ x + gain * power
        xs.append(x.copy())
        ts.append(ts[-1] + p.dt)
    return np.array(ts), np.array(xs)


def simulate_profile(p: Params):
    """Full run: profile -> current -> per-step losses -> Foster states.
    Losses evaluated at the current junction temp (T_j = T_amb + x_1)."""
    t, v, f, p_mech = acceleration_profile(p)
    i_rms = phase_current(p_mech)
    a, b = foster_matrices(p.r_foster, p.c_foster)
    ad = expm(a * p.dt)
    ainv = np.linalg.inv(a)
    gain = ainv @ (ad - np.eye(len(a))) @ b
    x = np.zeros(len(a))
    t_j = np.zeros(len(t))
    p_loss = np.zeros(len(t))
    for k in range(len(t)):
        tj = p.t_amb + x[0]
        pl = p_module(tj, i_rms[k])
        p_loss[k] = pl
        t_j[k] = tj
        x = ad @ x + gain * pl
    return {"t": t, "v": v, "p_mech": p_mech, "i_rms": i_rms,
            "t_j": t_j, "p_loss": p_loss}
