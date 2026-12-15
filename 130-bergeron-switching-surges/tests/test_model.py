import unittest
from dataclasses import replace
from pathlib import Path

import numpy as np

from bergeron.model import (LineConfig, bergeron_reflection_coefficients,
                            load_scenario, simulate)


ROOT = Path(__file__).resolve().parents[1]


class ReflectionTests(unittest.TestCase):
    def test_open_matched_and_short_load_reflections(self):
        self.assertEqual(bergeron_reflection_coefficients(300, 20, None)[1], 1.0)
        self.assertEqual(bergeron_reflection_coefficients(300, 20, 300)[1], 0.0)
        self.assertEqual(bergeron_reflection_coefficients(300, 20, 0.01)[1] < -0.99, True)


class BergeronTests(unittest.TestCase):
    def test_open_end_receives_no_wave_before_travel_time_and_doubles_first_arrival(self):
        scenario = load_scenario(ROOT / "examples/close_at_90deg.json")
        r = simulate(scenario)
        d = r["delay_samples"]
        close_index = int(round(r["breaker_close_time_s"] / r["time_step_s"]))
        first_index = close_index + d
        np.testing.assert_allclose(r["load_voltage_kv"][:first_index], 0.0, atol=1e-12)
        e_close = r["source_emf_kv"][close_index, 0]
        launched = e_close * r["surge_impedance_ohm"] / (r["surge_impedance_ohm"] + 20.0)
        self.assertAlmostEqual(r["load_voltage_kv"][first_index, 0], 2 * launched, places=9)
        self.assertAlmostEqual(r["load_current_ka"][first_index, 0], 0.0, places=12)

    def test_nonzero_phase_close_changes_first_arrival(self):
        at_zero = simulate(load_scenario(ROOT / "examples/close_at_0deg.json"))
        at_crest = simulate(load_scenario(ROOT / "examples/close_at_90deg.json"))
        self.assertGreater(at_crest["first_arrival_phase_a_kv"],
                           2.0 * at_zero["first_arrival_phase_a_kv"])
        self.assertGreater(at_crest["peak_line_to_line_kv"], at_zero["peak_line_to_line_kv"] * .9)

    def test_delay_and_close_times_must_align_with_dt(self):
        cfg = load_scenario(ROOT / "examples/close_at_90deg.json").config
        with self.assertRaises(ValueError):
            replace(cfg, propagation_speed_km_s=299000.0)
        with self.assertRaises(ValueError):
            replace(cfg, close_time_s=cfg.close_time_s + cfg.dt_s / 2)


if __name__ == "__main__":
    unittest.main()
