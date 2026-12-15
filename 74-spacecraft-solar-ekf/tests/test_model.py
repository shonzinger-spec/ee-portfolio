import unittest

from solar.model import (Config, SOLAR_CONSTANT_W_M2, environment, find_mpp, panel_current_a,
                         panel_power_w, simulate, solar_irradiance_w_m2)


class SolarDualEkfTests(unittest.TestCase):
    def test_inverse_square_orientation_and_eclipse(self):
        self.assertAlmostEqual(solar_irradiance_w_m2(2.0, 1.0, False), SOLAR_CONSTANT_W_M2 / 4)
        self.assertAlmostEqual(solar_irradiance_w_m2(1.0, 0.5, False), SOLAR_CONSTANT_W_M2 / 2)
        self.assertEqual(solar_irradiance_w_m2(1.0, 1.0, True), 0.0)
        with self.assertRaises(ValueError):
            solar_irradiance_w_m2(0, 1, False)

    def test_eclipse_timing(self):
        cfg = Config()
        _, dark, _, _ = environment(cfg.sunlit_s + 10, cfg)
        irradiance, lit, _, _ = environment(10, cfg)
        self.assertTrue(dark)
        self.assertFalse(lit)
        self.assertGreater(irradiance, 0)

    def test_single_diode_iv_and_mpp(self):
        cfg = Config()
        g = SOLAR_CONSTANT_W_M2
        isc = panel_current_a(0, g, 0, 25, cfg)
        voc = cfg.panel_voc_v
        self.assertAlmostEqual(isc, cfg.panel_isc_a, delta=0.01)
        self.assertEqual(panel_current_a(voc, g, 0, 25, cfg), 0)
        vmpp, pmpp = find_mpp(g, 0, 25, cfg)
        self.assertGreater(vmpp, 0.5 * voc)
        self.assertLess(vmpp, voc)
        self.assertGreater(pmpp, 0)
        self.assertAlmostEqual(pmpp, panel_power_w(vmpp, g, 0, 25, cfg))

    def test_dual_ekf_tracks_mpp_and_slow_degradation(self):
        cfg = Config(duration_days=7, dt_s=300, seed=74)
        samples, summary = simulate(cfg, sample_every_steps=24)
        self.assertGreater(len(samples), 1)
        self.assertGreater(summary["final_true_degradation"], cfg.initial_degradation)
        self.assertLess(summary["final_degradation_abs_error"], 0.025)
        lit_errors = [s.mppt_voltage_error_v for s in samples if s.true_mpp_power_w > 100]
        self.assertLess(sum(lit_errors) / len(lit_errors), 15)
        self.assertTrue(any(s.eclipse for s in samples))

    def test_long_run_has_finite_bounded_states(self):
        samples, summary = simulate(Config(duration_days=30, dt_s=300, seed=9), sample_every_steps=288)
        self.assertTrue(all(0 <= s.true_degradation < 1 for s in samples))
        self.assertTrue(all(0 <= s.estimated_degradation <= 0.8 for s in samples))
        self.assertTrue(all(s.power_w >= 0 and s.true_mpp_power_w >= s.power_w - 100 for s in samples))
        self.assertLess(summary["final_degradation_abs_error"], 0.005)


if __name__ == "__main__": unittest.main()
