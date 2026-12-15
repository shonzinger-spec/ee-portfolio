import unittest

from busway.model import (Config, COPPER_ALPHA_PER_C, COPPER_RHO_20_OHM_M, ambient_c, copper_resistance_ohm_m,
                          default_racks, downstream_current_a, powers_by_node, simulate, step_temperature_c)


class BuswayThermalTests(unittest.TestCase):
    def test_temperature_coefficient_increases_resistance(self):
        cfg = Config()
        cold = copper_resistance_ohm_m(20, cfg)
        hot = copper_resistance_ohm_m(90, cfg)
        self.assertAlmostEqual(cold, COPPER_RHO_20_OHM_M / cfg.conductor_area_per_phase_m2)
        self.assertGreater(hot, cold * 1.25)
        self.assertGreater(COPPER_ALPHA_PER_C, 0)

    def test_racks_are_uneven_and_upstream_current_is_largest(self):
        cfg = Config(duration_s=600)
        racks = default_racks(cfg)
        self.assertGreater(max(r.nominal_kw for r in racks), min(r.nominal_kw for r in racks))
        loads = powers_by_node(racks, 8 * 3600, cfg)
        current = downstream_current_a(loads, cfg)
        self.assertGreater(current[0], current[-1])
        self.assertGreater(current[0], 1000)

    def test_zero_load_uniform_state_stays_uniform(self):
        cfg = Config(duration_s=10, dt_s=1)
        initial = [ambient_c(0, cfg)] * cfg.nodes
        result = step_temperature_c(initial, [0.0] * cfg.nodes, 0, cfg)
        self.assertLess(max(abs(t - ambient_c(0, cfg)) for t in result), 1e-9)

    def test_short_transient_is_finite_and_heats_under_load(self):
        cfg = Config(length_m=20, dx_m=0.5, duration_s=600, dt_s=5)
        times, temps, currents = simulate(cfg)
        self.assertEqual(times[0], 0)
        self.assertEqual(times[-1], 600)
        self.assertGreater(max(max(row) for row in temps), min(temps[0]))
        self.assertGreater(max(currents[0]), 0)
        self.assertTrue(all(t < 150 for row in temps for t in row))

    def test_unstable_explicit_step_rejected(self):
        with self.assertRaises(ValueError):
            Config(dx_m=0.01, dt_s=10).validate()


if __name__ == "__main__":
    unittest.main()
