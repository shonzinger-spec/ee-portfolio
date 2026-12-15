import unittest
from dataclasses import replace
from pathlib import Path

import numpy as np

from pwv.model import (Scenario, analyze, load_scenario,
                       upsampled_zero_crossing)


ROOT = Path(__file__).resolve().parents[1]


class InterpolationTests(unittest.TestCase):
    def test_cubic_upsampled_crossing_resolves_fractional_sample(self):
        x = np.arange(8, dtype=float) - 2.3
        index = upsampled_zero_crossing(x, 3, 0.0, 16)
        self.assertAlmostEqual(index, 2.3, places=6)

    def test_crossing_rejects_wrong_direction_or_invalid_factor(self):
        x = np.arange(6, dtype=float)
        with self.assertRaises(ValueError):
            upsampled_zero_crossing(x, 3, 0.0, 16)
        with self.assertRaises(ValueError):
            upsampled_zero_crossing(-x, 3, -3.0, 0)


class PwvPipelineTests(unittest.TestCase):
    def test_low_noise_case_matches_beats_and_recovers_transit(self):
        r = analyze(load_scenario(ROOT / "examples/low_noise.json"))
        self.assertEqual(r["matched_pulse_count"], r["truth_beat_count"])
        self.assertLess(abs(r["transit_bias_ms"]), 6.0)
        self.assertLess(r["transit_rmse_ms"], 6.0)
        self.assertAlmostEqual(r["mean_transit_time_s"], .18, delta=.006)

    def test_noisier_case_reports_error_and_keeps_most_matches(self):
        r = analyze(load_scenario(ROOT / "examples/noisy_synchronized.json"))
        self.assertGreaterEqual(r["matched_pulse_count"], 20)
        self.assertLess(r["transit_rmse_ms"], 15.0)
        self.assertAlmostEqual(r["mean_transit_time_s"], .18, delta=.015)

    def test_increasing_upsample_factor_does_not_reduce_timing_resolution(self):
        scenario = load_scenario(ROOT / "examples/low_noise.json")
        low = analyze(replace(scenario, config=replace(scenario.config, upsample_factor=4)))
        high = analyze(replace(scenario, config=replace(scenario.config, upsample_factor=16)))
        self.assertGreater(low["upsampled_time_resolution_us"], high["upsampled_time_resolution_us"])
        self.assertLessEqual(high["transit_rmse_ms"], low["transit_rmse_ms"] + .1)


if __name__ == "__main__":
    unittest.main()
