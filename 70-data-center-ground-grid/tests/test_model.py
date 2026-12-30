import csv
import math
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from groundgrid.__main__ import run
from groundgrid.model import (Config, conductor_points, grid_current_a, rod_positions, sverak_grid_resistance_ohm,
                              surface_potential_v, tolerable_touch_step_v, voltage_profile)

SMALL = Config(grid_width_m=10, grid_length_m=10, grid_spacing_m=5, rod_count=4,
               soil_layer_resistivity_ohm_m=(100.0,), soil_layer_thickness_m=(10.0,))


class GroundGridTests(unittest.TestCase):
    def test_ieee80_50kg_published_tolerance_example(self):
        cfg = Config(soil_layer_resistivity_ohm_m=(60.0,), soil_layer_thickness_m=(10.0,),
                     rod_count=0, surface_resistivity_ohm_m=3000.0,
                     surface_layer_thickness_m=0.076, fault_duration_s=0.5, body_weight_kg=50)
        touch, step, cs = tolerable_touch_step_v(cfg)
        self.assertAlmostEqual(cs, 0.636, delta=0.001)
        self.assertAlmostEqual(touch, 634.0, delta=2.0)
        self.assertAlmostEqual(step, 2042.0, delta=3.0)

    def test_tolerable_voltage_follows_weight_and_duration(self):
        base = tolerable_touch_step_v(Config())
        heavier = tolerable_touch_step_v(Config(body_weight_kg=70))
        longer = tolerable_touch_step_v(Config(fault_duration_s=2.0))
        for k in (0, 1):
            self.assertAlmostEqual(heavier[k] / base[k], 0.157 / 0.116)
            self.assertAlmostEqual(longer[k] / base[k], 0.5)

    def test_surface_factor_uses_the_soil_under_the_surface_layer(self):
        cfg = Config(soil_layer_resistivity_ohm_m=(100.0, 900.0), soil_layer_thickness_m=(1.0, 9.0))
        self.assertAlmostEqual(tolerable_touch_step_v(cfg)[2], 1 - 0.09 * (1 - 100 / 3000) / (2 * 0.076 + 0.09))

    def test_layer_average_by_hand(self):
        # 0.6 m + 3 m rods: 1 m of 100 and 2.6 m of 250 ohm-m.
        self.assertAlmostEqual(Config().effective_soil_resistivity_ohm_m, (100 + 2.6 * 250) / 3.6)
        self.assertAlmostEqual(Config(rod_count=0).effective_soil_resistivity_ohm_m, 100.0)

    def test_resistance_and_grid_current_by_hand(self):
        # 20 m square, 10 m spacing, 0.5 m deep: 120 m of wire. 100*(1/120 + (1 + 1/1.1118034)/89.442719)
        cfg = Config(soil_layer_resistivity_ohm_m=(100.0,), soil_layer_thickness_m=(10.0,), rod_count=0,
                     grid_width_m=20, grid_length_m=20, grid_spacing_m=10, grid_depth_m=0.5)
        self.assertAlmostEqual(sverak_grid_resistance_ohm(cfg), 2.956971, places=5)
        self.assertAlmostEqual(replace(cfg, rod_count=5).total_buried_length_m, 135.0)
        self.assertAlmostEqual(grid_current_a(replace(cfg, decrement_factor=1.2)), 18_000.0)

    def test_surface_potential_matches_a_line_source(self):
        # Uniform finite line, 1 A, at depth h below its midpoint: rho*I/(2*pi*L) * 2*asinh(L/2h).
        cfg = Config(soil_layer_resistivity_ohm_m=(100.0,), soil_layer_thickness_m=(10.0,), rod_count=0,
                     fault_current_a=1.0, grid_current_split_factor=1.0)
        line = [(0.05 * (k + 0.5) - 10, 0.0, 0.6, 0.05) for k in range(400)]
        self.assertAlmostEqual(surface_potential_v(0, 0, cfg, line),
                               100 / (2 * math.pi * 20) * 2 * math.asinh(10 / 0.6), places=3)

    def test_far_potential_is_that_of_one_point(self):
        far = 5000.0
        self.assertAlmostEqual(surface_potential_v(far, 5, SMALL) / (100 * 15_000 / (2 * math.pi * (far - 5))), 1.0, places=4)

    def test_rods_are_on_the_perimeter_and_reach_down(self):
        self.assertEqual(rod_positions(SMALL), [(0, 0), (10, 0), (10, 10), (0, 10)])
        for count in (1, 7, 12, 64, 100):
            cfg = Config(rod_count=count)
            places = rod_positions(cfg)
            self.assertEqual(len(set(places)), count)
            for x, y in places:
                self.assertTrue(0 <= x <= 40 and 0 <= y <= 30)
                self.assertTrue(min(x, 40 - x, y, 30 - y) < 1e-9)
        rods = [p for p in conductor_points(SMALL) if p[2] > SMALL.grid_depth_m]
        self.assertAlmostEqual(sum(p[3] for p in rods), 12.0)
        self.assertAlmostEqual(max(p[2] for p in rods), 0.6 + 2.5)

    def test_symmetric_grid_gives_a_symmetric_map(self):
        points, _ = voltage_profile(SMALL)
        at = {(round(p.x_m, 6), round(p.y_m, 6)): p for p in points}
        for (x, y), p in at.items():
            for q in (at[(10 - x, y)], at[(x, 10 - y)], at[(y, x)]):
                self.assertAlmostEqual(p.surface_potential_v, q.surface_potential_v, places=6)
                self.assertAlmostEqual(p.step_v, q.step_v, places=6)

    def test_touch_and_step_definitions(self):
        points, s = voltage_profile(SMALL)
        gpr = s["ground_potential_rise_v"]
        self.assertAlmostEqual(gpr, sverak_grid_resistance_ohm(SMALL) * 15_000)
        corner = next(p for p in points if (p.x_m, p.y_m) == (10, 10))
        d = math.sqrt(0.5)
        here = surface_potential_v(10, 10, SMALL)
        self.assertAlmostEqual(corner.touch_v, gpr - here, places=6)
        self.assertAlmostEqual(corner.step_v, here - surface_potential_v(10 + d, 10 + d, SMALL), places=4)
        for p in points:
            gap = math.hypot(max(-p.x_m, 0, p.x_m - 10), max(-p.y_m, 0, p.y_m - 10))
            self.assertEqual(p.touch_v is None, gap > 1.000001)
            self.assertLessEqual(p.surface_potential_v, gpr)
        self.assertAlmostEqual(s["estimated_max_touch_v"], gpr - surface_potential_v(10 + d, 10 + d, SMALL), places=4)
        self.assertEqual(s["estimated_max_step_v"], max(p.step_v for p in points))

    def test_worst_locations_are_outside_the_grid(self):
        points, s = voltage_profile(Config())
        inside = [p for p in points if 0 <= p.x_m <= 40 and 0 <= p.y_m <= 30]
        self.assertGreater(s["estimated_max_touch_v"], max(p.touch_v for p in inside))
        self.assertGreater(s["touch_limit_ratio"], 1.0)
        self.assertGreater(s["step_limit_ratio"], 1.0)

    def test_map_spacing_does_not_hide_the_step_voltage(self):
        reference = voltage_profile(Config())[1]
        for spacing in (2.0, 3.0):
            points, s = voltage_profile(Config(profile_step_m=spacing))
            self.assertEqual({0.0, 40.0} - {p.x_m for p in points}, set())
            self.assertGreater(s["estimated_max_step_v"], 0.8 * reference["estimated_max_step_v"])
            self.assertGreater(s["estimated_max_touch_v"], 0.99 * reference["estimated_max_touch_v"])

    def test_points_limited_to_gpr_are_counted(self):
        points, s = voltage_profile(Config())
        self.assertEqual(s["map_points_limited_to_gpr"], sum(p.touch_v == 0 for p in points))

    def test_invalid_settings_rejected(self):
        for name in ("fault_current_a", "fault_duration_s", "decrement_factor", "grid_depth_m",
                     "surface_layer_thickness_m", "grid_current_split_factor", "rod_count", "profile_step_m"):
            for value in (math.nan, math.inf, -1.0):
                with self.subTest(name=name, value=value), self.assertRaises(ValueError):
                    voltage_profile(replace(Config(), **{name: value}))
        for changes in (dict(soil_layer_resistivity_ohm_m=(100, 200), soil_layer_thickness_m=(1,)),
                        dict(soil_layer_resistivity_ohm_m=(math.nan,), soil_layer_thickness_m=(1,)),
                        dict(fault_duration_s=0.01), dict(fault_duration_s=10.0), dict(decrement_factor=0.9),
                        dict(body_weight_kg=60), dict(grid_spacing_m=7.0), dict(rod_count=2.5), dict(map_margin_m=0.5)):
            with self.subTest(changes), self.assertRaises(ValueError):
                voltage_profile(Config(**changes))

    def test_exported_files_match_the_model(self):
        points, s = voltage_profile(SMALL)
        with tempfile.TemporaryDirectory() as tmp:
            run(Path(tmp), SMALL)
            rows = list(csv.DictReader((Path(tmp) / "surface_profile.csv").read_text().splitlines()))
            self.assertEqual(len(rows), len(points))
            self.assertAlmostEqual(max(float(r["estimated_touch_v"]) for r in rows if r["estimated_touch_v"]),
                                   max(p.touch_v for p in points if p.touch_v is not None), places=5)
            summary = dict(csv.reader((Path(tmp) / "summary.csv").read_text().splitlines()))
            self.assertAlmostEqual(float(summary["estimated_max_touch_v"]), s["estimated_max_touch_v"], places=3)
            self.assertIn("</svg>", (Path(tmp) / "grounding_map.svg").read_text())


if __name__ == "__main__":
    unittest.main()
