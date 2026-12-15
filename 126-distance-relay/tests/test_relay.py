import unittest

import numpy as np

from distance_relay.model import RelayConfig, Scenario, Zone, classify_zone, mho_contains, simulate, sliding_phasors
from distance_relay.model import load_scenario
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class FourierTests(unittest.TestCase):
    def test_one_cycle_estimator_recovers_absolute_rms_phasor(self):
        cfg = RelayConfig(60, 4800, 5 + 40j, (Zone(1, 4 + 32j, 0), Zone(2, 6 + 48j, .3), Zone(3, 10 + 80j, .8)))
        t = np.arange(240) / cfg.sample_rate_hz
        expected = 12.5 * np.exp(1j * .41)
        samples = np.sqrt(2) * np.real(expected * np.exp(2j * np.pi * cfg.frequency_hz * t))
        result = sliding_phasors(samples, cfg)
        np.testing.assert_allclose(result[79:], expected, atol=1e-11)
        self.assertTrue(np.isnan(result[:79].real).all())


class MhoTests(unittest.TestCase):
    def setUp(self):
        self.config = RelayConfig(60, 4800, 5 + 40j,
            (Zone(1, 4 + 32j, 0), Zone(2, 6 + 48j, .3), Zone(3, 10 + 80j, .8)))

    def test_circle_includes_origin_and_reach_boundary(self):
        reach = 4 + 32j
        self.assertTrue(mho_contains(0j, reach))
        self.assertTrue(mho_contains(reach, reach))
        self.assertFalse(mho_contains(reach * 1.01, reach))

    def test_selects_innermost_containing_zone(self):
        self.assertEqual(classify_zone(.4 * (5 + 40j), self.config), 1)
        self.assertEqual(classify_zone(1.0 * (5 + 40j), self.config), 2)
        self.assertEqual(classify_zone(1.6 * (5 + 40j), self.config), 3)
        self.assertIsNone(classify_zone(3.2 * (5 + 40j), self.config))


class ScenarioTests(unittest.TestCase):
    def test_zone1_trips_without_intentional_delay_after_phasor_pickup(self):
        result = simulate(load_scenario(ROOT / "examples/zone1_fault.json"))
        self.assertTrue(result["trip"])
        self.assertEqual(result["trip_zone"], 1)
        self.assertGreaterEqual(result["trip_time_s"], result["fault_time_s"])
        self.assertLess(result["trip_latency_from_fault_s"], 1 / 60 + 1 / 4800)

    def test_zone2_delays_and_does_not_use_zone1_timer(self):
        result = simulate(load_scenario(ROOT / "examples/zone2_fault.json"))
        self.assertTrue(result["trip"])
        self.assertEqual(result["trip_zone"], 2)
        self.assertGreaterEqual(result["trip_latency_from_fault_s"], .3)
        self.assertLess(result["trip_latency_from_fault_s"], .3 + 1 / 60 + 1 / 4800)

    def test_zone3_backup_delay_and_load_security(self):
        backup = simulate(load_scenario(ROOT / "examples/zone3_fault.json"))
        load = simulate(load_scenario(ROOT / "examples/load_no_trip.json"))
        self.assertEqual(backup["trip_zone"], 3)
        self.assertGreaterEqual(backup["trip_latency_from_fault_s"], .8)
        self.assertFalse(load["trip"])

    def test_invalid_zone_and_sampling_settings_are_rejected(self):
        with self.assertRaises(ValueError):
            RelayConfig(60, 4700, 5 + 40j, (Zone(1, 4 + 32j, 0), Zone(2, 6 + 48j, .3), Zone(3, 10 + 80j, .8)))
        with self.assertRaises(ValueError):
            RelayConfig(60, 4800, 5 + 40j, (Zone(1, 6 + 48j, 0), Zone(2, 4 + 32j, .3), Zone(3, 10 + 80j, .8)))


if __name__ == "__main__":
    unittest.main()
