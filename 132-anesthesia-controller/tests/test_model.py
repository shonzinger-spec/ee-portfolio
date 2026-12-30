import unittest
from dataclasses import replace
from pathlib import Path

from anesthesia_sim.model import bis_from_effect_site, load_scenario, simulate


ROOT = Path(__file__).resolve().parents[1]


class PlantTests(unittest.TestCase):
    def test_hill_pd_effect_is_bounded_and_monotonic(self):
        cfg = load_scenario(ROOT / "examples/nominal.json").config
        values = [bis_from_effect_site(x, cfg) for x in (0, .5, 1, 2, 10)]
        self.assertEqual(values[0], 100.0)
        self.assertTrue(all(a > b for a, b in zip(values, values[1:])))
        self.assertTrue(all(30.0 <= x <= 100.0 for x in values))


class SafetyAndControlTests(unittest.TestCase):
    def test_nominal_case_tracks_without_tripping_and_respects_output_slew(self):
        cfg = load_scenario(ROOT / "examples/nominal.json").config
        r = simulate(load_scenario(ROOT / "examples/nominal.json"))
        self.assertFalse(r["latched"])
        self.assertLess(abs(r["mean_true_bis_last_2s"] - cfg.target_bis), 6.0)
        self.assertGreaterEqual(r["maximum_command_normalized"], 0.0)
        self.assertLessEqual(r["maximum_command_normalized"], cfg.max_command)
        self.assertLessEqual(r["maximum_command_slew_per_s"], cfg.command_slew_per_s + 1e-9)

    def test_stale_monitor_latches_and_stops_command(self):
        r = simulate(load_scenario(ROOT / "examples/monitor_dropout.json"))
        self.assertTrue(r["latched"])
        self.assertEqual(r["latch_reason"], "BIS monitor stale or invalid")
        self.assertGreaterEqual(r["latch_time_s"], 8.0)
        self.assertLessEqual(r["latch_time_s"], 8.24)
        first_latched = next(i for i, x in enumerate(r["latched_trace"]) if x)
        self.assertTrue(all(x == 0 for x in r["command_normalized"][first_latched:]))

    def test_patient_sensitivity_variation_stays_inside_normalized_limits(self):
        r = simulate(load_scenario(ROOT / "examples/high_sensitivity.json"))
        self.assertLessEqual(r["maximum_command_normalized"], 1.0)
        self.assertGreaterEqual(r["minimum_true_bis"], 30.0)
        self.assertLessEqual(r["maximum_cumulative_input_au_s"], 12.0 + .02)

    def test_cumulative_input_limit_latches_and_stops_new_input(self):
        scenario = load_scenario(ROOT / "examples/nominal.json")
        cfg = replace(scenario.config, max_integrated_input_au_s=.5, duration_s=10.0)
        r = simulate(replace(scenario, config=cfg))
        self.assertTrue(r["latched"])
        self.assertEqual(r["latch_reason"], "normalized cumulative-input limit")
        self.assertLessEqual(r["maximum_cumulative_input_au_s"], .5 + cfg.max_command * cfg.dt_s)
        first_latched = next(i for i, x in enumerate(r["latched_trace"]) if x)
        self.assertTrue(all(x == 0 for x in r["command_normalized"][first_latched:]))

    def test_actuator_upper_bound_holds_under_extreme_controller_demand(self):
        scenario = load_scenario(ROOT / "examples/nominal.json")
        cfg = replace(scenario.config, target_bis=1.0,
                      kp_command_per_bis=1.0, ki_command_per_bis_s=0.0,
                      max_command=0.3, command_slew_per_s=20.0,
                      duration_s=2.0, max_integrated_input_au_s=10.0, low_bis_limit=0.5)
        result = simulate(replace(scenario, config=cfg))
        self.assertAlmostEqual(result["maximum_command_normalized"], .3, places=9)

    def nominal(self, **changes):
        scenario = load_scenario(ROOT / "examples/nominal.json")
        return simulate(replace(scenario, config=replace(scenario.config, **changes)))

    def test_delayed_monitor_is_stale_even_though_readings_keep_arriving(self):
        for delay in (0.5, 1.0, 5.0):
            r = self.nominal(monitor_delay_s=delay)
            self.assertEqual(r["latch_reason"], "BIS monitor stale or invalid")
            self.assertLessEqual(r["latch_time_s"], 0.44)
        self.assertFalse(self.nominal(monitor_delay_s=0.4)["latched"])

    def test_frozen_monitor_latches_before_the_index_falls_far(self):
        r = simulate(load_scenario(ROOT / "examples/monitor_freeze.json"))
        self.assertEqual(r["latch_reason"], "BIS reading frozen")
        self.assertAlmostEqual(r["latch_time_s"], 4.38, delta=0.03)
        self.assertGreater(r["minimum_true_bis"], 65.0)
        unprotected = self.nominal(sensor_freeze_start_s=4.0, frozen_limit_s=None)
        self.assertLess(unprotected["minimum_true_bis"], 45.0)

    def test_low_index_latches_and_stops_the_command(self):
        r = self.nominal(sensitivity_scale=10.0)
        self.assertEqual(r["latch_reason"], "BIS below low limit")
        first = next(i for i, x in enumerate(r["latched_trace"]) if x)
        self.assertTrue(all(x == 0 for x in r["command_normalized"][first:]))
        self.assertTrue(all(x < 45 for x in r["measured_bis"][first - 24:first + 1]))

    def test_no_false_latch_in_200_nominal_noise_sequences(self):
        for seed in range(200):
            self.assertFalse(self.nominal(rng_seed=seed)["latched"], seed)

    def test_monitor_delay_is_applied(self):
        r = self.nominal(monitor_delay_s=0.3, monitor_noise_sd=1e-9)
        error = max(abs(a - b) for a, b in zip(r["measured_bis"][15:], r["true_bis"][:-15]))
        self.assertLess(error, 1e-6)

    def test_trace_rows_are_consistent(self):
        cfg = load_scenario(ROOT / "examples/nominal.json").config
        r = self.nominal()
        for effect, bis in zip(r["effect_site_au"], r["true_bis"]):
            self.assertAlmostEqual(bis_from_effect_site(effect, cfg), bis, places=12)

    def test_integral_does_not_wind_up_while_saturated(self):
        # A weak command cannot reach the target, so the controller stays saturated. When the
        # effect finally passes the target the command must leave its limit promptly.
        r = self.nominal(max_command=0.35, ki_command_per_bis_s=0.05, sensitivity_scale=1.3,
                         max_integrated_input_au_s=100.0, duration_s=60.0)
        self.assertFalse(r["latched"])
        crossing = next(i for i, b in enumerate(r["true_bis"]) if b < 65.0)
        self.assertLess(min(r["command_normalized"][crossing:crossing + 100]), 0.30)

    def test_invalid_supervisor_settings_are_rejected(self):
        cfg = load_scenario(ROOT / "examples/nominal.json").config
        for changes in ({"low_bis_limit": 70.0}, {"low_bis_time_s": 0.0}, {"frozen_limit_s": 0.0},
                        {"monitor_noise_sd": 0.0}, {"sensor_freeze_start_s": 99.0}):
            with self.assertRaises(ValueError):
                replace(cfg, **changes)


if __name__ == "__main__":
    unittest.main()
