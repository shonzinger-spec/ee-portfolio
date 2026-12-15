import unittest

from orbit.model import Config, is_eclipse, simulate, solar_power_w


class OrbitPowerTests(unittest.TestCase):
    def test_550km_orbit_period_and_eclipse_match_expected_geometry(self):
        cfg = Config()
        self.assertAlmostEqual(cfg.orbit_period_s / 60, 95.65, delta=0.1)
        self.assertAlmostEqual(cfg.eclipse_duration_s / 60, 35.6, delta=0.2)
        self.assertAlmostEqual(cfg.sunlit_duration_s / 60, 60.0, delta=0.2)
        self.assertFalse(is_eclipse(0, cfg))
        self.assertTrue(is_eclipse(cfg.orbit_period_s / 2, cfg))

    def test_high_beta_orbit_has_no_eclipse(self):
        cfg = Config(inclination_deg=0, sun_declination_deg=90)
        self.assertAlmostEqual(abs(cfg.beta_angle_deg), 90)
        self.assertEqual(cfg.eclipse_duration_s, 0)
        self.assertGreater(solar_power_w(cfg.orbit_period_s / 2, cfg), 0)

    def test_battery_soc_bounds_and_energy_balance(self):
        cfg = Config(duration_days=3, dt_s=10)
        samples, summary = simulate(cfg, sample_interval_s=60)
        self.assertGreater(len(samples), 100)
        self.assertGreaterEqual(summary["minimum_soc"], cfg.minimum_soc)
        self.assertLessEqual(summary["maximum_soc"], cfg.maximum_soc)
        self.assertAlmostEqual(summary["battery_energy_balance_residual_wh"], 0, delta=1e-5)
        self.assertEqual(summary["unserved_load_energy_wh"], 0)
        self.assertGreater(summary["charge_energy_wh"], 0)
        self.assertGreater(summary["discharge_energy_wh"], 0)

    def test_solar_is_zero_inside_shadow_and_positive_in_sunlight(self):
        cfg = Config()
        self.assertEqual(solar_power_w(cfg.orbit_period_s / 2, cfg), 0)
        self.assertGreater(solar_power_w(0, cfg), 0)

    def test_invalid_soc_rejected(self):
        with self.assertRaises(ValueError):
            Config(initial_soc=0.1, minimum_soc=0.2).validate()


if __name__ == "__main__": unittest.main()
