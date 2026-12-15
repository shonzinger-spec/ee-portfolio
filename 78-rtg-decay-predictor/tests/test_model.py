import math
import unittest

from rtg.model import Config, simulate, state_at_year


class RtgDecayTests(unittest.TestCase):
    def test_pu238_activity_and_heat_halve_at_half_life(self):
        cfg = Config()
        start = state_at_year(0, cfg)
        half = state_at_year(cfg.pu238_half_life_years, cfg)
        self.assertAlmostEqual(half["activity_bq"] / start["activity_bq"], 0.5, places=10)
        self.assertAlmostEqual(half["thermal_power_w"] / start["thermal_power_w"], 0.5, places=10)

    def test_initial_electrical_power_is_calibrated(self):
        cfg = Config()
        row = state_at_year(0, cfg)
        self.assertAlmostEqual(row["electrical_power_w"], cfg.initial_electrical_power_w, places=8)
        self.assertGreater(row["thermal_power_w"], row["electrical_power_w"])
        self.assertGreater(row["conversion_efficiency"], 0)
        self.assertLess(row["conversion_efficiency"], 1)

    def test_50_year_power_declines_from_decay_and_material_drift(self):
        cfg = Config()
        start = state_at_year(0, cfg)
        end = state_at_year(50, cfg)
        heat_fraction = math.exp(-math.log(2) * 50 / cfg.pu238_half_life_years)
        self.assertAlmostEqual(end["heat_fraction"], heat_fraction)
        self.assertLess(end["electrical_power_w"], start["electrical_power_w"])
        self.assertLess(end["seebeck_fraction"], start["seebeck_fraction"])
        self.assertGreater(end["electrical_power_w"], 0)

    def test_fuel_mass_scales_initial_activity_and_thermal_power(self):
        a = Config(fuel_mass_kg=2)
        b = Config(fuel_mass_kg=4)
        ra, rb = state_at_year(0, a), state_at_year(0, b)
        self.assertAlmostEqual(rb["activity_bq"] / ra["activity_bq"], 2)
        self.assertAlmostEqual(rb["thermal_power_w"] / ra["thermal_power_w"], 2)

    def test_mission_sampling_and_physical_bounds(self):
        rows, summary = simulate(Config(mission_years=50, sample_interval_years=0.1))
        self.assertEqual(len(rows), 501)
        self.assertEqual(rows[0]["year"], 0)
        self.assertEqual(rows[-1]["year"], 50)
        self.assertTrue(all(0 < r["conversion_efficiency"] < 1 for r in rows))
        self.assertLess(summary["final_electrical_power_w"], summary["initial_electrical_power_w"])

    def test_invalid_negative_year_rejected(self):
        with self.assertRaises(ValueError):
            state_at_year(-1, Config())


if __name__ == "__main__": unittest.main()
