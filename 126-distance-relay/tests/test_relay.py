from dataclasses import replace
from pathlib import Path
import unittest

import numpy as np

from distance_relay.model import (RelayConfig, Zone, classify_zone, load_scenario, mho_contains,
                                  run_relay, simulate, sliding_phasors, window_misfit)

ROOT = Path(__file__).resolve().parents[1]
LINE = 5 + 40j
ZONES = (Zone(1, .8 * LINE, 0), Zone(2, 1.2 * LINE, .3), Zone(3, 2 * LINE, .8))
CONFIG = RelayConfig(60, 4800, LINE, ZONES)
CYCLE = 1 / 60
STEP = 1 / 4800


def example(name, **changes):
    return replace(load_scenario(ROOT / f"examples/{name}.json"), **changes)


def custom(fraction, duration=1.5, noise=0.0, harmonic=0.0, seed=0, current=5000.0):
    """Relay result for a fault whose position (in line lengths) is a function of time."""
    scenario = example("zone2_fault", duration_s=duration)
    rng = np.random.default_rng(seed)
    t = np.arange(0, duration, STEP)
    faulted = t >= scenario.fault_time_s
    z = np.array([fraction(x) for x in t]) * LINE
    voltage, amps = np.empty((len(t), 3)), np.empty((len(t), 3))
    for phase, shift in enumerate((0, -2 * np.pi / 3, 2 * np.pi / 3)):
        angle = 2 * np.pi * 60 * t + shift
        amps[:, phase] = np.sqrt(2) * np.where(faulted, current, 500) * np.cos(angle)
        voltage[:, phase] = np.sqrt(2) * np.where(faulted, current * np.abs(z) * np.cos(angle + np.angle(z)),
                                                  132800 * np.cos(angle))
        amps[:, phase] += np.sqrt(2) * harmonic * current * np.cos(5 * angle)
    voltage += rng.normal(0, noise * 132800, voltage.shape)
    amps += rng.normal(0, noise * current, amps.shape)
    return run_relay(scenario, t, voltage, amps)


class FourierTests(unittest.TestCase):
    def test_one_cycle_estimator_recovers_absolute_rms_phasor(self):
        t = np.arange(240) / CONFIG.sample_rate_hz
        expected = 12.5 * np.exp(1j * .41)
        samples = np.sqrt(2) * np.real(expected * np.exp(2j * np.pi * CONFIG.frequency_hz * t))
        result = sliding_phasors(samples, CONFIG)
        np.testing.assert_allclose(result[79:], expected, atol=1e-11)
        self.assertTrue(np.isnan(result[:79].real).all())

    def test_misfit_is_zero_for_a_sinusoid_and_large_across_a_step(self):
        t = np.arange(400) * STEP
        samples = np.cos(2 * np.pi * 60 * t) * np.where(np.arange(400) < 200, 1, 10)
        misfit = window_misfit(samples, sliding_phasors(samples, CONFIG), CONFIG)
        self.assertTrue(np.isnan(misfit[:79]).all())
        self.assertLess(np.max(misfit[79:200]), 1e-6)
        self.assertGreater(np.min(misfit[205:270]), .05)
        self.assertLess(np.max(misfit[279:]), 1e-6)


class MhoTests(unittest.TestCase):
    def test_circle_includes_origin_and_reach_boundary(self):
        reach = 4 + 32j
        self.assertTrue(mho_contains(0j, reach))
        self.assertTrue(mho_contains(reach, reach))
        self.assertFalse(mho_contains(reach * 1.01, reach))

    def test_circle_is_directional_and_limits_resistance(self):
        reach = 4 + 32j
        self.assertFalse(mho_contains(-.1 * reach, reach), "a fault behind the relay")
        half_width = abs(reach) / 2 * reach / abs(reach) * -1j
        self.assertTrue(mho_contains(reach / 2 + .99 * half_width, reach))
        self.assertFalse(mho_contains(reach / 2 + 1.01 * half_width, reach))

    def test_selects_innermost_containing_zone(self):
        for fraction, zone in ((.4, 1), (1.0, 2), (1.6, 3), (3.2, None), (-.2, None)):
            self.assertEqual(classify_zone(fraction * LINE, CONFIG), zone)


class ScenarioTests(unittest.TestCase):
    def test_zone1_trips_within_one_cycle_at_every_fault_instant(self):
        for k in range(80):
            result = simulate(example("zone1_fault", fault_time_s=.15 + k * STEP, duration_s=.25))
            self.assertEqual(result["trip_zone"], 1)
            self.assertGreater(result["trip_latency_from_fault_s"], 0)
            self.assertLess(result["trip_latency_from_fault_s"], CYCLE + STEP)

    def test_faults_beyond_zone1_never_trip_it_at_any_instant(self):
        for fraction in (.81, .85, .9, 1.0, 1.1, 1.19, 1.4):
            for resistance in (0.0, .5):
                for k in range(80):
                    result = simulate(example("zone2_fault", fault_fraction=fraction, fault_resistance_ohm=resistance,
                                              fault_time_s=.15 + k * STEP, duration_s=.22))
                    self.assertFalse(result["trip"], (fraction, resistance, k))

    def test_zone_delays(self):
        for name, zone, delay in (("zone2_fault", 2, .3), ("zone3_fault", 3, .8)):
            result = simulate(example(name))
            self.assertEqual(result["trip_zone"], zone)
            self.assertGreaterEqual(result["trip_latency_from_fault_s"], delay)
            self.assertLess(result["trip_latency_from_fault_s"], delay + CYCLE + 2 * STEP)

    def test_load_does_not_trip(self):
        self.assertFalse(simulate(example("load_no_trip"))["trip"])

    def test_fault_moving_between_zones_still_trips_on_the_zone3_timer(self):
        result = custom(lambda t: 1.0 if int(t / .2) % 2 else 1.4)
        self.assertEqual(result["trip_zone"], 3)
        self.assertAlmostEqual(result["trip_time_s"], .15 + CYCLE + .8, delta=CYCLE)

    def test_fault_moving_from_zone3_to_zone2_uses_the_zone2_delay(self):
        result = custom(lambda t: 1.4 if t < .45 else 1.0)
        self.assertEqual(result["trip_zone"], 2)
        self.assertAlmostEqual(result["trip_time_s"], .45 + CYCLE + .3, delta=CYCLE)

    def test_fault_moving_into_zone1_trips_without_waiting(self):
        result = custom(lambda t: 1.4 if t < .45 else .4)
        self.assertEqual(result["trip_zone"], 1)
        self.assertLess(result["trip_time_s"], .45 + CYCLE + 2 * STEP)

    def test_cleared_fault_resets_the_timers(self):
        result = custom(lambda t: 1.0 if .15 <= t < .4 or .6 <= t < .85 else 5.0)
        self.assertFalse(result["trip"])

    def test_noise_at_the_zone_boundary_does_not_block_backup(self):
        for seed in range(4):
            result = custom(lambda t: 1.2, noise=.01, seed=seed)
            self.assertIn(result["trip_zone"], (2, 3))
            self.assertLess(result["trip_time_s"], .15 + .8 + 2 * CYCLE)

    def test_lasting_distortion_delays_but_does_not_block_a_trip(self):
        result = custom(lambda t: .4, harmonic=.3)
        self.assertEqual(result["trip_zone"], 1)
        self.assertLess(result["trip_time_s"], .15 + CYCLE + 2 * STEP)

    def test_low_current_does_not_trip(self):
        rng = np.random.default_rng(1)
        t = np.arange(0, 1.2, STEP)
        noise = run_relay(example("zone2_fault", duration_s=1.2), t, rng.normal(0, 5, (len(t), 3)),
                          rng.normal(0, .5, (len(t), 3)))
        self.assertFalse(noise["trip"])
        self.assertFalse(custom(lambda t: .4, current=49)["trip"])
        self.assertEqual(custom(lambda t: .4, current=51)["trip_zone"], 1)

    def test_invalid_settings_are_rejected(self):
        for rate, zones, extra in (
                (4700, ZONES, {}), (4800, (Zone(1, 6 + 48j, 0), Zone(2, 4 + 32j, .3), ZONES[2]), {}),
                (4800, (Zone(1, 4 + 32j, .9), ZONES[1], ZONES[2]), {}), (4800, ZONES[:2], {}),
                (4800, ZONES, {"min_current_a_rms": 0}), (4800, ZONES, {"max_window_misfit": float("nan")})):
            with self.assertRaises(ValueError):
                RelayConfig(60, rate, LINE, zones, **extra)
        for reach in (-4 - 32j, 4 - 32j, 0j, complex("nan")):
            with self.assertRaises(ValueError):
                Zone(1, reach, 0)


if __name__ == "__main__":
    unittest.main()
