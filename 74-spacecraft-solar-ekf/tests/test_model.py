import csv
import math
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from solar.__main__ import run
from solar.model import (Config, Estimator, SOLAR_CONSTANT_W_M2 as G, environment, find_mpp, panel_current_a, panel_power_w,
                         panel_voltage_limit, scalar_kalman_update, simulate, solar_irradiance_w_m2)

MONTH = Config(duration_days=30)


class PanelTests(unittest.TestCase):
    def test_inverse_square_orientation_and_eclipse(self):
        self.assertAlmostEqual(solar_irradiance_w_m2(2.0, 1.0, False), G / 4)
        self.assertAlmostEqual(solar_irradiance_w_m2(1.0, 0.5, False), G / 2)
        self.assertEqual(solar_irradiance_w_m2(1.0, 1.0, True), 0.0)
        with self.assertRaises(ValueError):
            solar_irradiance_w_m2(0, 1, False)

    def test_environment(self):
        cfg = Config()
        self.assertTrue(environment(3600, cfg)[1])
        self.assertFalse(environment(3599, cfg)[1])
        self.assertFalse(environment(5700, cfg)[1])
        # Day 0.75 is a quarter of the three-day tilt cycle; 64800 s is 2100 s into its orbit.
        irradiance, _, distance, tilt = environment(0.75 * 86400, cfg)
        self.assertAlmostEqual(tilt, 0.45)
        self.assertAlmostEqual(irradiance, G * math.cos(0.45) / distance**2)
        self.assertAlmostEqual(distance, 1 + 0.5 * 0.75 / 365)

    def test_single_diode_curve(self):
        cfg = Config()
        self.assertAlmostEqual(panel_current_a(0, G, 0, 25, cfg), 40)
        self.assertAlmostEqual(panel_current_a(0, G / 2, 0.1, 25, cfg), 18)
        self.assertEqual(panel_current_a(120, G, 0, 25, cfg), 0)
        self.assertAlmostEqual(panel_voltage_limit(G, 0, 45, cfg), 120 * 0.94)
        self.assertAlmostEqual(panel_voltage_limit(G / 2, 0, 25, cfg), 120 - 3.2 * math.log(2))
        # Current at 110 V: 40*(1 - exp(-10/3.2)).
        self.assertAlmostEqual(panel_current_a(110, G, 0, 25, cfg), 40 * (1 - math.exp(-10 / 3.2)), places=6)

    def test_peak_matches_a_fine_search(self):
        cfg = Config()
        for g, d, temp in ((G, 0, 25), (0.4 * G, 0.3, 40), (0.2 * G, 0.05, 10)):
            voltage, power = find_mpp(g, d, temp, cfg)
            limit = panel_voltage_limit(g, d, temp, cfg)
            best = max((panel_power_w(limit * k / 20000, g, d, temp, cfg), limit * k / 20000) for k in range(20001))
            self.assertAlmostEqual(voltage, best[1], delta=0.02)
            self.assertGreaterEqual(power, best[0] - 1e-9)
        self.assertEqual(find_mpp(0, 0, 25, cfg), (0.0, 0.0))


class EstimatorTests(unittest.TestCase):
    def test_kalman_update_by_hand(self):
        # Variance 4, sensitivity 2, noise 16: gain 8/32.
        x, p = scalar_kalman_update(1.0, 4.0, 2.0, 2.0, 16.0)
        self.assertAlmostEqual(x, 1.5)
        self.assertAlmostEqual(p, 2.0)

    def test_health_check_finds_lost_current_whatever_the_temperature(self):
        cfg = Config()
        for wrong in (-10, 0, 10):
            e = Estimator(cfg)
            for _ in range(5):
                e.check_health(55, panel_current_a(55, G, 0.12, 50, cfg), G, 50 + wrong, 0)
            self.assertAlmostEqual(e.degradation, 0.12, places=4)

    def test_slope_filter_finds_a_hidden_voltage_shift(self):
        cfg = Config(power_noise_sigma_w=1.0)
        for shift in (-3.0, 0.0, 2.5):
            def power(v):
                return panel_power_w(v - shift, G, 0, 50, cfg)
            e = Estimator(cfg)
            for k in range(200):
                v = e.mpp_v(G, 50)
                e.observe_slope((v - 1, power(v - 1)), (v + 1, power(v + 1)), G, 50, 300)
            true_peak = max((power(80 + k / 100), 80 + k / 100) for k in range(4000))[1]
            self.assertAlmostEqual(e.mpp_v(G, 50), true_peak, delta=0.3)
            self.assertLess(e.offset_var, 1.0)


class MissionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.samples, cls.summary = simulate(MONTH, 7)

    def test_tracks_degradation_and_voltage(self):
        s = self.summary
        # 30 days of (1.5% + 0.5%/distance^2) a year.
        self.assertAlmostEqual(s["final_true_degradation"], 0.02 + 30 / 365.25 * (0.015 + 0.005 / 1.5), delta=3e-4)
        self.assertLess(s["final_degradation_abs_error"], 6e-4)
        self.assertLess(s["mpp_voltage_rms_error_v"], 0.3)
        self.assertLess(s["max_mpp_voltage_error_after_day_1_v"], 0.6)
        self.assertGreater(s["energy_captured_fraction"], 0.99)
        self.assertLessEqual(s["energy_captured_fraction"], 1.0)

    def test_radiation_damage_falls_with_distance(self):
        near = simulate(replace(MONTH, final_distance_au=1.0))[1]["final_true_degradation"]
        far = simulate(replace(MONTH, initial_distance_au=3.0, final_distance_au=3.0))[1]["final_true_degradation"]
        self.assertAlmostEqual(near - 0.02, 30 / 365.25 * 0.020, places=7)
        self.assertAlmostEqual(far - 0.02, 30 / 365.25 * (0.015 + 0.005 / 9), places=7)

    def test_finds_heavy_degradation(self):
        for start in (0.0, 0.3, 0.6):
            s = simulate(replace(MONTH, duration_days=10, initial_degradation=start))[1]
            self.assertLess(s["final_degradation_abs_error"], 1e-3)

    def test_temperature_error_does_not_matter_but_light_error_does(self):
        for bias in (-5.0, 5.0):
            s = simulate(replace(MONTH, temperature_sensor_bias_c=bias))[1]
            self.assertLess(s["final_degradation_abs_error"], 1e-3)
            self.assertLess(s["mpp_voltage_rms_error_v"], 0.4)
        high = simulate(replace(MONTH, irradiance_sensor_gain=1.01))[1]
        self.assertAlmostEqual(high["final_estimated_degradation"] - high["final_true_degradation"], 0.0096, delta=0.001)

    def test_estimator_never_uses_the_hidden_state(self):
        # Two missions that differ only in how the panel really ages start with the same first voltages.
        a = simulate(replace(MONTH, duration_days=1), 1)[0]
        b = simulate(replace(MONTH, duration_days=1, initial_degradation=0.5), 1)[0]
        self.assertEqual(a[0].operating_voltage_v, b[0].operating_voltage_v)
        self.assertAlmostEqual(a[0].operating_voltage_v, 0.5 * panel_voltage_limit(a[0].irradiance_w_m2, 0, 50, MONTH))

    def test_perturb_and_observe_baseline_is_worse_but_works(self):
        s = simulate(replace(MONTH, tracking="perturb"))[1]
        self.assertGreater(s["energy_captured_fraction"], 0.95)
        self.assertGreater(s["mpp_voltage_rms_error_v"], 3 * self.summary["mpp_voltage_rms_error_v"])
        # Started 50 V too high there is no current at all; it must walk straight back down.
        high = simulate(replace(MONTH, duration_days=1, tracking="perturb", mppt_initial_voltage_v=160.0))[1]
        self.assertGreater(high["energy_captured_fraction"], 0.6)

    def test_nothing_is_estimated_in_the_dark(self):
        dark = [s for s in self.samples if s.eclipse]
        self.assertTrue(dark)
        for s in dark:
            self.assertIsNone(s.estimated_mpp_voltage_v)
            self.assertIsNone(s.mppt_voltage_error_v)
            self.assertEqual((s.power_w, s.operating_voltage_v), (0.0, 0.0))
        self.assertTrue(all(s.estimated_mpp_voltage_v for s in self.samples if not s.eclipse))

    def test_invalid_settings_rejected(self):
        for changes in (dict(current_noise_sigma_a=math.nan), dict(current_noise_sigma_a=-1.0), dict(panel_isc_a=math.nan),
                        dict(initial_degradation=1.0), dict(sunlit_s=6000.0), dict(dt_s=7.0), dict(tracking="magic"),
                        dict(irradiance_sensor_gain=0.0), dict(health_check_readings=0)):
            with self.subTest(changes), self.assertRaises(ValueError):
                simulate(replace(MONTH, **changes))
        with self.assertRaises(ValueError):
            simulate(MONTH, 0)

    def test_exported_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            run(Path(tmp), replace(MONTH, duration_days=5))
            rows = list(csv.DictReader((Path(tmp) / "mission_trace.csv").read_text().splitlines()))
            self.assertEqual(len(rows), 6)
            for row in rows:
                self.assertEqual(row["estimated_mpp_voltage_v"] == "", row["eclipse"] == "1")
            self.assertIn("</svg>", (Path(tmp) / "dual_ekf.svg").read_text())


if __name__ == "__main__":
    unittest.main()
