import unittest
from pathlib import Path

import numpy as np

from hvdc_lcc.model import firing_schedule, load_scenario, positive_sequence_voltage, simulate


ROOT = Path(__file__).resolve().parents[1]


class SequenceTests(unittest.TestCase):
    def test_balanced_set_has_no_negative_sequence(self):
        v1, v2_ratio = positive_sequence_voltage(500.0, 0.0)
        self.assertAlmostEqual(abs(v1), 500.0 / np.sqrt(3), places=10)
        self.assertLess(v2_ratio, 1e-12)

    def test_phase_angle_skew_produces_negative_sequence(self):
        balanced, _ = positive_sequence_voltage(500.0, 0.0)
        skewed, v2_ratio = positive_sequence_voltage(500.0, 20.0)
        self.assertLess(abs(skewed), abs(balanced))
        self.assertGreater(v2_ratio, 0.15)


class FiringScheduleTests(unittest.TestCase):
    def test_two_interleaved_bridges_emit_twelve_pulses_per_cycle(self):
        events = firing_schedule(15.0, 60.0, cycles=1)
        self.assertEqual(len(events), 12)
        angles = [e["electrical_deg"] for e in events]
        np.testing.assert_allclose(np.diff(angles), np.full(11, 30.0))
        self.assertEqual(sum(e["bridge"] == "bridge_a" for e in events), 6)
        self.assertEqual(sum(e["bridge"] == "bridge_b" for e in events), 6)


class ControlTests(unittest.TestCase):
    def test_power_loop_recovers_after_twenty_degree_phase_skew(self):
        r = simulate(load_scenario(ROOT / "examples/phase_imbalance.json"))
        self.assertGreater(r["max_negative_sequence_ratio_pct"], 15.0)
        self.assertLess(abs(r["steady_state_power_error_pct"]), 2.0)
        self.assertGreater(r["post_disturbance_mean_power_mw"], 0.98 * r["target_power_mw"])
        self.assertLess(r["alpha_min_deg"], 20.0)
        self.assertGreater(r["min_dc_current_ka"], 0.0)

    def test_severe_skew_reaches_firing_limit_and_reports_power_loss(self):
        r = simulate(load_scenario(ROOT / "examples/strong_imbalance.json"))
        self.assertEqual(r["alpha_min_deg"], 5.0)
        self.assertEqual(r["post_disturbance_mean_power_mw"], 0.0)
        self.assertGreater(r["max_negative_sequence_ratio_pct"], 25.0)


if __name__ == "__main__":
    unittest.main()
