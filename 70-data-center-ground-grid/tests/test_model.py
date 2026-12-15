import math
import unittest

from groundgrid.model import (Config, grid_current_a, sverak_grid_resistance_ohm, surface_factor_cs,
                              tolerable_touch_step_v, voltage_profile)


class GroundGridTests(unittest.TestCase):
    def test_ieee80_50kg_published_tolerance_example(self):
        cfg = Config(soil_layer_resistivity_ohm_m=(60.0,), soil_layer_thickness_m=(10.0,),
                     rod_count=0, surface_resistivity_ohm_m=3000.0,
                     surface_layer_thickness_m=0.076, fault_duration_s=0.5, body_weight_kg=50)
        touch, step, cs = tolerable_touch_step_v(cfg, soil_rho=60.0)
        self.assertAlmostEqual(cs, 0.636, delta=0.001)
        self.assertAlmostEqual(touch, 634.0, delta=2.0)
        self.assertAlmostEqual(step, 2042.0, delta=3.0)

    def test_70kg_body_threshold_exceeds_50kg(self):
        base = Config(body_weight_kg=50)
        heavier = Config(body_weight_kg=70)
        self.assertGreater(tolerable_touch_step_v(heavier)[0], tolerable_touch_step_v(base)[0])
        self.assertAlmostEqual(tolerable_touch_step_v(heavier)[0] / tolerable_touch_step_v(base)[0], 0.157 / 0.116)

    def test_sverak_resistance_and_grid_current(self):
        cfg = Config(soil_layer_resistivity_ohm_m=(100.0,), soil_layer_thickness_m=(10.0,), rod_count=0,
                     grid_width_m=20, grid_length_m=20, grid_spacing_m=10, grid_depth_m=0.5)
        expected = 100 * (1 / cfg.total_buried_length_m + 1 / math.sqrt(20 * cfg.grid_area_m2)
                          * (1 + 1 / (1 + cfg.grid_depth_m * math.sqrt(20 / cfg.grid_area_m2))))
        self.assertAlmostEqual(sverak_grid_resistance_ohm(cfg), expected)
        self.assertAlmostEqual(grid_current_a(cfg), cfg.fault_current_a * cfg.grid_current_split_factor * cfg.decrement_factor)

    def test_profile_is_finite_and_maps_grid_area(self):
        cfg = Config(grid_width_m=10, grid_length_m=10, grid_spacing_m=5, profile_step_m=1,
                     soil_layer_resistivity_ohm_m=(100,), soil_layer_thickness_m=(10,), rod_count=2)
        profile, summary = voltage_profile(cfg)
        self.assertEqual(len(profile), 121)
        self.assertTrue(all(math.isfinite(p.surface_potential_v + p.touch_v + p.step_v) for p in profile))
        self.assertGreater(summary["ground_potential_rise_v"], 0)
        self.assertGreaterEqual(summary["estimated_max_touch_v"], 0)
        self.assertGreaterEqual(summary["estimated_max_step_v"], 0)

    def test_invalid_multilayer_vectors_rejected(self):
        with self.assertRaises(ValueError):
            Config(soil_layer_resistivity_ohm_m=(100, 200), soil_layer_thickness_m=(1,)).validate()


if __name__ == "__main__": unittest.main()
