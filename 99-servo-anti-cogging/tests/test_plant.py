"""Plant model: cogging harmonics, friction law, energy balance, encoder."""

import math

import numpy as np
import pytest

from servo_cogging import (MechanicalPlant, PlantConfig, cogging_torque,
                           cogging_potential, dissipated_power,
                           encode_angle, friction_torque)
from servo_cogging.plant import TWO_PI

PLANT = PlantConfig()


def test_cogging_periodic_and_zero_mean():
    theta = np.linspace(0.0, TWO_PI, 72000, endpoint=False)
    t = cogging_torque(PLANT, theta)
    assert abs(t[0] - cogging_torque(PLANT, np.array([theta[0] + TWO_PI]))[0]) < 5e-15
    assert abs(float(np.mean(t))) < 1e-12          # pure sines, no DC
    # worst-case peak is the coherent sum of all harmonics
    assert float(np.max(np.abs(t))) <= sum(PLANT.harmonic_amplitudes_nm) + 1e-12


def test_cogging_spectrum_matches_harmonic_table():
    from servo_cogging import angle_harmonics
    theta = np.arange(8192) * TWO_PI / 8192
    spec = angle_harmonics(theta, cogging_torque(PLANT, theta), 360,
                           n_bins=8192)
    for order, amp in zip(PLANT.harmonic_orders, PLANT.harmonic_amplitudes_nm):
        assert abs(spec[order - 1] - amp) < 1e-9
    others = spec.copy()
    others[np.asarray(PLANT.harmonic_orders) - 1] = 0.0
    assert float(np.max(others)) < 1e-9


def test_cogging_is_gradient_of_potential():
    rng = np.random.default_rng(7)
    theta = rng.uniform(0.0, TWO_PI, 200)
    eps = 1e-6
    num = -(cogging_potential(PLANT, theta + eps)
            - cogging_potential(PLANT, theta - eps)) / (2 * eps)
    assert float(np.max(np.abs(num - cogging_torque(PLANT, theta)))) < 1e-8


def test_friction_tanh_saturates_to_coulomb_pair():
    for w in (0.5, 2.0, 20.0):
        assert abs(friction_torque(PLANT, np.array([w]))[0]
                   - (PLANT.viscous_nms_per_rad * w + PLANT.coulomb_nm)) < 1e-8
        assert abs(friction_torque(PLANT, np.array([-w]))[0]
                   - (-PLANT.viscous_nms_per_rad * w - PLANT.coulomb_nm)) < 1e-8
    assert friction_torque(PLANT, np.array([0.0]))[0] == 0.0


def test_spin_down_energy_balance():
    plant = MechanicalPlant(PLANT, theta0_rad=0.3, omega0_rad_s=5.0)
    ts = 1.0e-4
    e0 = plant.kinetic_energy_j() + plant.potential_energy_j()
    w = []
    for _ in range(10000):
        plant.step(0.0, ts)
        w.append(plant.omega)
    w = np.array(w)
    e1 = plant.kinetic_energy_j() + plant.potential_energy_j()
    diss = float(np.sum(dissipated_power(PLANT, 0.5 * (w[:-1] + w[1:]))) * ts)
    assert abs((e1 - e0) + diss) <= 1e-3 * diss
    assert plant.omega < 5.0 and w.min() > 0        # monotone decay, no stall


def test_rk4_fourth_order_convergence():
    """Halving dt cuts the final-state error ~16x (4th order)."""
    def final_omega(dt, n):
        p = MechanicalPlant(PLANT, theta0_rad=0.1, omega0_rad_s=3.0)
        for _ in range(n):
            p.step(0.0, dt)
        return p.omega

    t_end = 0.2
    w_coarse = final_omega(t_end / 500, 500)
    w_fine = final_omega(t_end / 1000, 1000)
    w_ref = final_omega(t_end / 4000, 4000)
    err_c = abs(w_coarse - w_ref)
    err_f = abs(w_fine - w_ref)
    assert err_c > 1e-12 and err_f > 1e-12
    assert 8.0 < err_c / err_f < 32.0               # ~16x, loose bounds


def test_encoder_quantization_bounded():
    rng = np.random.default_rng(11)
    theta = rng.uniform(-1.0, TWO_PI + 1.0, 5000)
    lsb = PLANT.encoder_rad_per_count
    q = encode_angle(PLANT, theta)
    err = np.abs(q - np.mod(theta, TWO_PI))
    # allow one LSB of wraparound slack at the 0/2*pi seam
    err = np.minimum(err, np.abs(err - TWO_PI))
    assert float(np.max(err)) <= 0.5 * lsb + 1e-12
    assert np.all((q >= 0.0) & (q < TWO_PI + 1e-12))


def test_cogging_periods_per_rev_is_slot_pole_lcm():
    assert PLANT.cogging_periods_per_rev == math.lcm(PLANT.slots, PLANT.poles)
    assert PLANT.harmonic_orders == (60, 120, 180)
    assert abs(PLANT.cogging_rms_nm
               - math.sqrt(sum(a * a for a in PLANT.harmonic_amplitudes_nm) / 2)) < 1e-15


def test_invalid_plant_configs_rejected():
    with pytest.raises(ValueError):
        PlantConfig(inertia_kg_m2=0.0)
    with pytest.raises(ValueError):
        PlantConfig(torque_limit_nm=-1.0)
    with pytest.raises(ValueError):
        PlantConfig(harmonic_amplitudes_nm=(1e-3, 2e-3),
                    harmonic_phases_rad=(0.0,))
    with pytest.raises(ValueError):
        PlantConfig(slots=0)
    with pytest.raises(ValueError):
        PlantConfig(harmonic_amplitudes_nm=(0.0, 1e-3, 2e-3),
                    harmonic_phases_rad=(0.0, 0.0, 0.0))
