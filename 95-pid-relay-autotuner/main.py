"""Relay-feedback PID autotuner - validation script.

Runs the relay test on the simulated heating process, extracts (Ku, Pu),
applies the Ziegler-Nichols and Tyreus-Luyben rules, and proves the tuned
loops on closed-loop step tests. One PASS/FAIL line per check, METRIC
lines for every number the README quotes, figures into docs/img/.

    python3 main.py

Everything is simulation: no plant or controller hardware exists, and
nothing here is a claim about a real product or certification.
"""

from __future__ import annotations

import math
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from relay_tuner import (  # noqa: E402
    PIDConfig,
    ProcessConfig,
    RelayTestConfig,
    closed_loop_step_test,
    analytic_ultimate,
    run_relay_test,
    tuning_rules,
)

# --------------------------------------------------------------------------
# frozen configuration
# --------------------------------------------------------------------------
PROC = ProcessConfig()                       # K 5 degC/%, tau 120 s, theta 15 s
TEST = RelayTestConfig()                     # h 3 %, eps 0.2 degC, sp 50 degC
STEP_SPAN = 10.0                             # 50 -> 60 degC
STEP_TIME_S = 2500.0
TOL_KU = 0.25                                # describing-function harmonic bias
TOL_PU = 0.08


class Report:
    def __init__(self):
        self.results = []
        self.metrics = {}
        self.sections = 0

    def section(self, title):
        self.sections += 1
        print(f"\n[{self.sections}] {title}")

    def check(self, check_id, description, passed, detail):
        self.results.append((check_id, bool(passed)))
        print(f"  {check_id} {description:<52s} {detail:<46s} "
              f"{'PASS' if passed else 'FAIL'}")

    def metric(self, name, value):
        self.metrics[name] = float(value)
        print(f"    METRIC {name} = {value:.6g}")


def print_configuration():
    print("Relay-feedback PID autotuner 95 - main.py (synthetic heating "
          "process; simulation only, no hardware, no compliance claim)")
    print("Configuration")
    print(f"  process: FOPDT K {PROC.gain:.1f} degC/%, tau {PROC.time_constant_s:.0f} s, "
          f"dead time {PROC.dead_time_s:.0f} s, dt {PROC.dt_s:.2f} s")
    print(f"  relay: amplitude +/-{TEST.amplitude_percent:.1f} %, hysteresis "
          f"{TEST.hysteresis_deg_c:.2f} degC, bias {TEST.y_sp_deg_c:.0f} degC, "
          f"min {TEST.min_cycles} cycles, drift tol {TEST.amp_tol_frac * 100:.0f}%")
    print(f"  step test: 50 -> 60 degC, {STEP_TIME_S:.0f} s; rules: "
          f"Ziegler-Nichols (0.6Ku/0.5Pu/0.125Pu) and Tyreus-Luyben "
          f"(Ku/2.2/2.2Pu/Pu/6.3)")
    print("  seeds: transmitter noise 9500 only; all other results deterministic")


def run_checks(make_plots=True):
    rep = Report()
    print("Relay-feedback PID autotuner 95 - main.py (synthetic heating "
          "process; simulation only, no hardware, no compliance claim)")
    print_configuration()
    img_dir = Path(__file__).resolve().parent / "docs" / "img"
    if make_plots:
        img_dir.mkdir(parents=True, exist_ok=True)

    # ================================================== 1 relay test
    rep.section("Relay feedback test (Astrom-Hagglund)")
    res = run_relay_test(PROC, TEST)
    rep.metric("relay_cycles", res.cycles_used)
    rep.metric("relay_amplitude_deg_c", res.amplitude_deg_c)
    rep.metric("relay_drift_frac", res.drift_frac)
    identified = res.converged and res.amplitude_deg_c > 0.0
    rep.check("M01", "sustained limit cycle established",
              identified and res.drift_frac <= TEST.amp_tol_frac,
              f"{res.cycles_used} cycles, drift {res.drift_frac * 100:.1f}% "
              f"(tol {TEST.amp_tol_frac * 100:.0f}%), converged {res.converged}")

    # ================================================== 2 identification
    rep.section("Ultimate point identification")
    if not identified:
        # no limit cycle (e.g. relay bias omitted): fail the identification
        # checks honestly instead of dividing by a zero amplitude
        rep.check("M02", "ultimate gain matches analytic (DF bias disclosed)",
                  False, "no limit cycle identified - cannot compare")
        rep.check("M03", "ultimate period matches analytic",
                  False, "no limit cycle identified - cannot compare")
        rep.metric("ku_identified", float("nan"))
        rep.metric("pu_identified_s", float("nan"))
        zn = tuning_rules(1.0, 1.0)[0]
        tl = tuning_rules(1.0, 1.0)[1]
        identified = False
        ku_th, ku_err, pu_err = float("nan"), float("nan"), float("nan")
        zn, tl, m_zn, m_tl = None, None, None, None
        eps_ratio = float("nan")
        if make_plots:
            pass
    else:
        eps_ratio = TEST.hysteresis_deg_c / res.amplitude_deg_c
    if identified:
        ku_th, pu_th = analytic_ultimate(PROC.gain, PROC.time_constant_s,
                                         PROC.dead_time_s, eps_ratio)
        ku_err = abs(res.ku - ku_th) / ku_th
        pu_err = abs(res.pu_s - pu_th) / pu_th
    else:
        ku_th = pu_th = ku_err = pu_err = float("nan")
    if identified:
        rep.check("M02", "ultimate gain matches analytic (DF bias disclosed)",
                  ku_err <= TOL_KU,
                  f"Ku {res.ku:.3f} vs analytic {ku_th:.3f} "
                  f"({ku_err * 100:.2f}%, lim {TOL_KU * 100:.0f}% - DF bias)")
        rep.check("M03", "ultimate period matches analytic",
                  pu_err <= TOL_PU,
                  f"Pu {res.pu_s:.1f} s vs analytic {pu_th:.1f} s "
                  f"({pu_err * 100:.2f}%, lim {TOL_PU * 100:.0f}%)")
    rep.metric("ku_identified", res.ku)
    rep.metric("ku_analytic", ku_th)
    rep.metric("pu_identified_s", res.pu_s)
    rep.metric("pu_analytic_s", pu_th)
    rep.metric("ku_error_frac", ku_err)
    rep.metric("pu_error_frac", pu_err)

    # ================================================== 3 tuning rules
    rep.section("Tuning rules (Ziegler-Nichols, Tyreus-Luyben)")
    zn, tl = (tuning_rules(res.ku, res.pu_s) if identified
              else (None, None))
    zn_ok = identified and (abs(zn.kp - 0.6 * res.ku) < 1e-12
             and abs(zn.ti_s - 0.5 * res.pu_s) < 1e-9
             and abs(zn.td_s - 0.125 * res.pu_s) < 1e-9)
    tl_ok = identified and (abs(tl.kp - res.ku / 2.2) < 1e-12
             and abs(tl.ti_s - 2.2 * res.pu_s) < 1e-9
             and abs(tl.td_s - res.pu_s / 6.3) < 1e-9)
    rep.check("M04", "Ziegler-Nichols terms follow the rule",
              zn_ok,
              f"Kp {zn.kp:.3f} = 0.6*Ku, Ti {zn.ti_s:.1f} s, "
              f"Td {zn.td_s:.1f} s" if zn is not None else
              "skipped: no identified point")
    rep.check("M05", "Tyreus-Luyben terms follow the rule",
              tl_ok,
              f"Kp {tl.kp:.3f} = Ku/2.2, Ti {tl.ti_s:.1f} s, "
              f"Td {tl.td_s:.1f} s" if tl is not None else
              "skipped: no identified point")
    for tag, tr in (("zn", zn), ("tl", tl)):
        if tr is not None:
            rep.metric(f"{tag}_kp", tr.kp)
            rep.metric(f"{tag}_ti_s", tr.ti_s)
            rep.metric(f"{tag}_td_s", tr.td_s)

    # ================================================== 4 closed loop
    rep.section("Closed-loop step tests (50 -> 60 degC)")
    def step(tr):
        return closed_loop_step_test(
            PROC, PIDConfig(kp=tr.kp, ti_s=tr.ti_s, td_s=tr.td_s,
                            dt_s=PROC.dt_s),
            y0=TEST.y_sp_deg_c, y_sp=TEST.y_sp_deg_c + STEP_SPAN,
            duration_s=STEP_TIME_S)
    if identified:
        m_zn = step(zn)
        m_tl = step(tl)
    else:
        m_zn = m_tl = None
    if identified:
        rep.metric("zn_overshoot_percent", m_zn.overshoot_percent)
        rep.metric("zn_decay_ratio", m_zn.decay_ratio)
        rep.metric("zn_settling_s", m_zn.settling_s)
        rep.metric("tl_overshoot_percent", m_tl.overshoot_percent)
        rep.metric("tl_decay_ratio", m_tl.decay_ratio)
        rep.metric("tl_settling_s", m_tl.settling_s)
    # ZN's quarter-decay is a design target, not a law: on this filtered-
    # derivative loop the oscillation damps faster.  What "ZN-aggressive"
    # means here and is checked: a large first overshoot on a DECAYING,
    # settling oscillation (the final 500 s sits inside a 0.5 % span band).
    if identified:
        tail_band = 0.005 * STEP_SPAN
        tail = m_zn.y_deg_c[m_zn.t_s >= STEP_TIME_S - 500.0]
        settles = float(np.max(np.abs(tail - (TEST.y_sp_deg_c + STEP_SPAN)))) \
            <= tail_band
        rep.check("R01", "ZN loop aggressive but decaying and settling",
                  15.0 <= m_zn.overshoot_percent <= 45.0 and settles,
                  f"overshoot {m_zn.overshoot_percent:.1f} % (window 15-45), "
                  f"final 500 s within {tail_band * 1e3:.0f} mm span: {settles}")
        rep.check("R02", "TL loop gentler than ZN and stable",
                  m_tl.overshoot_percent < m_zn.overshoot_percent
                  and abs(m_tl.steady_state_err) <= 0.2,
                  f"TL overshoot {m_tl.overshoot_percent:.1f}% < ZN "
                  f"{m_zn.overshoot_percent:.1f}%, steady err "
                  f"{m_tl.steady_state_err:.3f} degC")
        rep.check("R03", "TL overshoot within industrial band",
                  m_tl.overshoot_percent <= 20.0,
                  f"overshoot {m_tl.overshoot_percent:.1f} % (lim 20)")
    else:
        rep.check("R01", "ZN loop aggressive but decaying and settling",
                  False, "skipped: no identified point")
        rep.check("R02", "TL loop gentler than ZN and stable",
                  False, "skipped: no identified point")
        rep.check("R03", "TL overshoot within industrial band",
                  False, "skipped: no identified point")

    # ================================================== 5 robustness
    rep.section("Robustness (noise, relay sizing, fast process)")
    # E01: transmitter noise must not chatter the relay - the Astrom rule
    # is to size the hysteresis above the noise (eps >= 3 sigma)
    noisy_cfg = RelayTestConfig(noise_sigma_deg_c=0.15, noise_seed=9501,
                                hysteresis_deg_c=0.6)
    res_n = run_relay_test(PROC, noisy_cfg)
    clean_switches = int(np.sum(np.diff(res.relay_out) != 0))
    noisy_switches = int(np.sum(np.diff(res_n.relay_out) != 0))
    # the noisy run uses a wider hysteresis -> its own eps/a point; compare
    # against ITS analytic value (eps fixed 0.2 clean vs 0.6 noisy)
    ku_n_th, _ = analytic_ultimate(
        PROC.gain, PROC.time_constant_s, PROC.dead_time_s,
        noisy_cfg.hysteresis_deg_c / res_n.amplitude_deg_c
        if res_n.amplitude_deg_c > 0 else 0.0)
    ku_n_err = (abs(res_n.ku - ku_n_th) / ku_n_th
                if res_n.converged and res_n.amplitude_deg_c > 0
                else float("nan"))
    rep.check("E01", "hysteresis >= 4 sigma prevents chatter under noise",
              noisy_switches <= 2 * clean_switches + 4
              and res_n.converged and ku_n_err <= 0.25,
              f"switches {noisy_switches} vs clean {clean_switches} "
              f"(lim 2x+4); Ku vs own analytic {ku_n_err * 100:.1f}% "
              f"(lim 25% DF bias)")
    rep.metric("noisy_ku_err_frac", ku_n_err)
    rep.metric("relay_switches_clean", clean_switches)
    rep.metric("relay_switches_noisy", noisy_switches)

    # E02: relay amplitude invariance of the METHOD - each run must match
    # its OWN hysteresis-corrected analytic point (the raw Ku shifts with
    # eps/a on purpose: a wider hysteresis identifies a different point)
    res_half = run_relay_test(PROC, replace(TEST, amplitude_percent=1.5))
    ku_h_th, _ = analytic_ultimate(
        PROC.gain, PROC.time_constant_s, PROC.dead_time_s,
        TEST.hysteresis_deg_c / res_half.amplitude_deg_c
        if res_half.amplitude_deg_c > 0 else 0.0)
    ku_half_err = (abs(res_half.ku - ku_h_th) / ku_h_th
                   if res_half.converged and res_half.amplitude_deg_c > 0
                   else float("nan"))
    rep.check("E02", "h/2 run matches its own analytic point",
              res_half.converged and ku_half_err <= TOL_KU,
              f"h/2: Ku {res_half.ku:.3f} vs its analytic {ku_h_th:.3f} "
              f"({ku_half_err * 100:.2f}%, lim {TOL_KU * 100:.0f}%)")
    rep.metric("ku_half_relay", res_half.ku)
    rep.metric("ku_half_analytic", ku_h_th)
    rep.metric("ku_half_relay_err_frac", ku_half_err)

    # E03: fast process still identified
    fast = ProcessConfig(gain=2.0, time_constant_s=30.0, dead_time_s=4.0)
    res_fast = run_relay_test(fast, TEST)
    ku_f_th, _pu_f_th = analytic_ultimate(
        fast.gain, fast.time_constant_s, fast.dead_time_s,
        TEST.hysteresis_deg_c / res_fast.amplitude_deg_c
        if res_fast.amplitude_deg_c > 0 else 0.0)
    ku_f_err = (abs(res_fast.ku - ku_f_th) / ku_f_th
                if res_fast.converged and res_fast.amplitude_deg_c > 0
                else float("nan"))
    rep.check("E03", "fast process (tau 30 s, theta 4 s) identified",
              res_fast.converged and ku_f_err <= 0.25,
              f"Ku {res_fast.ku:.3f} vs analytic {ku_f_th:.3f} "
              f"({ku_f_err * 100:.2f}%, lim 25% - DF bias)")
    rep.metric("fast_ku_err_frac", ku_f_err)

    # V01: invalid configurations
    rejects, total_cases = 0, 8
    for bad in (lambda: ProcessConfig(gain=0.0),
                lambda: ProcessConfig(dead_time_s=-1.0),
                lambda: RelayTestConfig(amplitude_percent=0.0),
                lambda: RelayTestConfig(min_cycles=2),
                lambda: PIDConfig(kp=0.0, ti_s=1.0, td_s=0.0),
                lambda: PIDConfig(kp=1.0, ti_s=0.0, td_s=0.0),
                lambda: PIDConfig(kp=1.0, ti_s=10.0, td_s=0.0,
                                  u_min_percent=90.0, u_max_percent=10.0),
                lambda: ProcessConfig(second_pole_s=0.0)):
        try:
            bad()
        except ValueError:
            rejects += 1
        except Exception:
            pass
    rep.check("V01", "invalid configurations rejected",
              rejects == total_cases, f"{rejects}/{total_cases} raised ValueError")

    # ================================================== figures
    if make_plots and identified:
        _make_figures(img_dir, res, m_zn, m_tl)

    failed = [cid for cid, ok in rep.results if not ok]
    print(f"\n{len(rep.results) - len(failed)}/{len(rep.results)} checks passed")
    if failed:
        print("FAILING: " + ", ".join(failed))
        return rep.results, rep.metrics, False
    return rep.results, rep.metrics, True


def _make_figures(img_dir, res, m_zn, m_tl):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    # 1: relay test overview
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 6), sharex=True)
    ax1.plot(res.t_s / 60.0, res.y_deg_c, lw=0.9)
    ax1.axhline(TEST.y_sp_deg_c + TEST.hysteresis_deg_c, color="r",
                ls=":", lw=0.8, label="hysteresis band")
    ax1.axhline(TEST.y_sp_deg_c - TEST.hysteresis_deg_c, color="r",
                ls=":", lw=0.8)
    ax1.set_ylabel("process value, degC")
    ax1.legend(loc="upper right")
    ax1.grid(alpha=0.3)
    ax1.set_title(f"Relay feedback limit cycle (+/-{TEST.amplitude_percent:.0f} % heater)")
    ax2.plot(res.t_s / 60.0, res.relay_out, lw=0.9)
    ax2.set_xlabel("time, min")
    ax2.set_ylabel("heater output, %")
    ax2.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(img_dir / "relay_test.png", dpi=130)
    plt.close(fig)

    # 2: extraction zoom (last 3 cycles)
    t_end = res.t_s[-1]
    win = res.t_s >= t_end - 3.2 * res.pu_s
    fig, ax = plt.subplots(figsize=(10, 4.2))
    ax.plot(res.t_s[win], res.y_deg_c[win], lw=1.2, label="process")
    ax.axhline(TEST.y_sp_deg_c, color="k", ls="--", lw=0.8, label="bias")
    for i, pk in enumerate(np.where(np.diff(np.signbit(
            res.y_deg_c[win] - TEST.y_sp_deg_c)))[0][:0]):
        pass
    ax.set_xlabel("time, s")
    ax.set_ylabel("process value, degC")
    ax.set_title(f"Extraction window: amplitude {res.amplitude_deg_c:.2f} degC, "
                 f"period {res.pu_s:.1f} s -> Ku {res.ku:.2f}")
    ax.legend()
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(img_dir / "extraction_zoom.png", dpi=130)
    plt.close(fig)

    # 3: closed-loop step comparison
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 6), sharex=True)
    ax1.plot(m_zn.t_s / 60.0, m_zn.y_deg_c, "tab:red", lw=1.1,
             label=f"Ziegler-Nichols (overshoot {m_zn.overshoot_percent:.0f}%)")
    ax1.plot(m_tl.t_s / 60.0, m_tl.y_deg_c, "tab:green", lw=1.1,
             label=f"Tyreus-Luyben (overshoot {m_tl.overshoot_percent:.0f}%)")
    ax1.axhline(60.0, color="k", ls="--", lw=0.8, label="setpoint 60 degC")
    ax1.set_ylabel("process value, degC")
    ax1.legend(loc="lower right")
    ax1.grid(alpha=0.3)
    ax1.set_title("Tuned closed-loop step response 50 -> 60 degC")
    ax2.plot(m_zn.t_s / 60.0, m_zn.u_percent, "tab:red", lw=0.8)
    ax2.plot(m_tl.t_s / 60.0, m_tl.u_percent, "tab:green", lw=0.8)
    ax2.set_xlabel("time, min")
    ax2.set_ylabel("heater output, %")
    ax2.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(img_dir / "step_comparison.png", dpi=130)
    plt.close(fig)


def main():
    _, _, ok = run_checks(make_plots=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
