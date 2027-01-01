import csv
import math
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from orbit.model import (Config, break_even_array_m2, is_eclipse, load_power_w, orbit_margin_wh,
                         simulate, solar_power_w)

STILL = Config(plane_drift=False)


def shadow_from_vectors(time_s, cfg):
    """Shadow test from positions in space, without the beta-angle formula."""
    i, node = math.radians(cfg.inclination_deg), math.radians(cfg.raan_deg)
    dec, ra = math.radians(cfg.sun_declination_deg), math.radians(cfg.sun_right_ascension_deg)
    sun = (math.cos(dec) * math.cos(ra), math.cos(dec) * math.sin(ra), math.sin(dec))
    p = (math.cos(node), math.sin(node), 0.0)
    q = (-math.sin(node) * math.cos(i), math.cos(node) * math.cos(i), math.sin(i))
    dot = lambda a, b: sum(x * y for x, y in zip(a, b))
    noon = math.atan2(dot(q, sun), dot(p, sun))
    angle = noon + 2 * math.pi * time_s / cfg.orbit_period_s
    radius = 6378.1366 + cfg.altitude_km
    place = [radius * (math.cos(angle) * a + math.sin(angle) * b) for a, b in zip(p, q)]
    along = dot(place, sun)
    return along < 0 and math.sqrt(dot(place, place) - along**2) < 6378.1366


class GeometryTests(unittest.TestCase):
    def test_550km_orbit_period_and_eclipse_match_expected_geometry(self):
        self.assertAlmostEqual(STILL.orbit_period_s / 60, 95.65, delta=0.01)
        self.assertAlmostEqual(STILL.eclipse_duration_s / 60, 35.61, delta=0.01)
        self.assertAlmostEqual(STILL.sunlit_duration_s / 60, 60.04, delta=0.01)
        self.assertFalse(is_eclipse(0, STILL))
        self.assertTrue(is_eclipse(STILL.orbit_period_s / 2, STILL))

    def test_shadow_matches_positions_in_space(self):
        for node in (0, 30, 65, 140, 250):
            for declination in (-23.4, 0, 15):
                cfg = replace(STILL, raan_deg=node, sun_declination_deg=declination, sun_right_ascension_deg=20)
                wrong = sum(is_eclipse(t, cfg) != shadow_from_vectors(t, cfg)
                            for t in [cfg.orbit_period_s * (k + .5) / 2000 for k in range(2000)])
                self.assertEqual(wrong, 0)

    def test_high_beta_orbit_has_no_eclipse(self):
        cfg = replace(STILL, inclination_deg=0, sun_declination_deg=90)
        self.assertAlmostEqual(abs(cfg.beta_angle_deg), 90)
        self.assertEqual(cfg.eclipse_duration_s, 0)
        self.assertGreater(solar_power_w(cfg.orbit_period_s / 2, cfg), 0)

    def test_plane_drift_matches_known_orbits(self):
        # A 98 degree orbit near 700 km keeps pace with the Sun: 0.9856 degrees a day eastward.
        self.assertAlmostEqual(Config(altitude_km=700, inclination_deg=98.19).node_drift_deg_per_day, 0.9856, delta=0.01)
        cfg = Config()
        self.assertAlmostEqual(cfg.node_drift_deg_per_day, -4.63, delta=0.01)
        expected = math.degrees(math.asin(math.sin(math.radians(51.6)) * math.sin(math.radians(-5 * (4.6334 + 0.98565)))))
        self.assertAlmostEqual(cfg.beta_at(5 * 86400), expected, delta=0.01)
        self.assertEqual(STILL.beta_at(5 * 86400), STILL.beta_angle_deg)

    def test_shadow_shortens_as_the_plane_turns(self):
        orbits = []
        simulate(Config(duration_days=7), 600, orbits)
        self.assertAlmostEqual(orbits[0]["eclipse_min"], 35.61, delta=0.01)
        self.assertLess(orbits[-1]["eclipse_min"], 34.0)


class PowerTests(unittest.TestCase):
    def test_solar_power_by_hand(self):
        self.assertAlmostEqual(solar_power_w(0, STILL), 1361 * 3.4 * 0.29 * 0.92 * 0.92, places=6)
        self.assertAlmostEqual(solar_power_w(0, replace(STILL, solar_distance_au=2)), solar_power_w(0, STILL) / 4)
        self.assertEqual(solar_power_w(STILL.orbit_period_s / 2, STILL), 0)

    def test_load_window_repeats_every_orbit(self):
        for start in (0, 3 * STILL.orbit_period_s):
            self.assertEqual(load_power_w(start + 599, STILL), 1000)
            self.assertEqual(load_power_w(start + 601, STILL), 650)

    def test_one_orbit_by_hand(self):
        sun = 1361 * 3.4 * 0.29 * 0.92 * 0.92
        dark, light = STILL.eclipse_duration_s / 3600, STILL.sunlit_duration_s / 3600
        gained = ((sun - 650) * (light - 1 / 6) + (sun - 1000) / 6) * 0.94 - 650 * dark / 0.92
        self.assertAlmostEqual(orbit_margin_wh(STILL), gained, places=6)
        self.assertLess(gained, -17)

    def test_simulation_agrees_with_a_plain_one_second_model(self):
        for cfg in (STILL, replace(STILL, raan_deg=50), replace(STILL, solar_array_area_m2=5.0, maximum_charge_w=500),
                    replace(STILL, battery_capacity_wh=500)):
            cfg = replace(cfg, duration_days=0.5)
            energy = 0.8 * cfg.battery_capacity_wh
            missed = unused = charged = 0.0
            sun = 1361 * cfg.solar_array_area_m2 * 0.29 * 0.92 * 0.92
            for n in range(43200):
                t = n + .5
                net = (0 if shadow_from_vectors(t, cfg) else sun) - (1000 if t % cfg.orbit_period_s < 600 else 650)
                if net > 0:
                    used = min(net, cfg.maximum_charge_w, (0.98 * cfg.battery_capacity_wh - energy) / 0.94 * 3600)
                    energy += used * 0.94 / 3600; charged += used / 3600; unused += (net - used) / 3600
                else:
                    given = min(-net, (energy - 0.15 * cfg.battery_capacity_wh) * 0.92 * 3600)
                    energy -= given / 0.92 / 3600; missed += (-net - given) / 3600
            r = simulate(cfg)[1]
            self.assertAlmostEqual(r["final_soc"] * cfg.battery_capacity_wh, energy, delta=1.5)
            self.assertAlmostEqual(r["unserved_load_energy_wh"], missed, delta=1.5)
            self.assertAlmostEqual(r["unused_solar_energy_wh"], unused, delta=3)
            self.assertAlmostEqual(r["charge_energy_wh"], charged, delta=3)

    def test_exact_number_of_steps(self):
        cfg = replace(STILL, duration_days=600 / 86400, dt_s=10)
        samples, r = simulate(cfg, 60)
        self.assertAlmostEqual(r["charge_energy_wh"], (solar_power_w(0, cfg) - 1000) / 6, places=6)
        self.assertEqual(samples[0].soc, 0.80)
        self.assertEqual(len(samples), 11)
        self.assertAlmostEqual(samples[-1].soc, r["final_soc"])

    def test_answer_does_not_depend_on_the_time_step(self):
        results = [simulate(Config(duration_days=3, dt_s=dt), 600)[1]["final_soc"] for dt in (10, 60, 300)]
        self.assertAlmostEqual(results[0], results[1], places=8)
        self.assertAlmostEqual(results[0], results[2], places=8)

    def test_bounds_and_energy_balance(self):
        _, r = simulate(replace(STILL, duration_days=7))
        self.assertAlmostEqual(r["minimum_soc"], STILL.minimum_soc, places=9)
        self.assertLessEqual(r["maximum_soc"], STILL.maximum_soc)
        self.assertAlmostEqual(r["battery_energy_balance_residual_wh"], 0, delta=1e-5)
        big = simulate(replace(STILL, duration_days=1, solar_array_area_m2=8.0))[1]
        self.assertAlmostEqual(big["maximum_soc"], STILL.maximum_soc, places=9)

    def test_battery_power_limits(self):
        samples, r = simulate(replace(STILL, duration_days=0.2, maximum_discharge_w=400, maximum_charge_w=100))
        self.assertAlmostEqual(max(s.battery_power_w for s in samples), 400)
        self.assertAlmostEqual(min(s.battery_power_w for s in samples), -100)
        self.assertAlmostEqual(max(s.unserved_load_w for s in samples), 250)
        self.assertGreater(r["unserved_load_energy_wh"], 0)


class SizingTests(unittest.TestCase):
    def test_default_satellite_runs_short_and_says_so(self):
        for cfg, hour in ((STILL, 76.0), (Config(), 101.5)):
            r = simulate(cfg)[1]
            self.assertLess(r["first_orbit_margin_wh"], 0)
            self.assertGreater(r["unserved_load_energy_wh"], 10)
            self.assertAlmostEqual(r["first_unserved_load_h"], hour, delta=0.1)

    def test_lowest_charge_falls_orbit_by_orbit(self):
        orbits = []
        simulate(STILL, 600, orbits)
        lows = [o["minimum_soc"] for o in orbits if o["complete"]]
        self.assertTrue(all(b < a for a, b in zip(lows[:40], lows[1:41])))
        self.assertEqual(sum(1 - o["complete"] for o in orbits), 1)

    def test_orbit_table_matches_the_trace(self):
        orbits = []
        samples, _ = simulate(replace(STILL, duration_days=0.5), 10, orbits)
        for o in orbits[:-1]:
            inside = [s.soc for s in samples if s.orbit_number == o["orbit"]]
            self.assertAlmostEqual(o["minimum_soc"], min(inside), delta=0.002)
            self.assertAlmostEqual(o["start_soc"], inside[0], delta=0.002)
            self.assertAlmostEqual(o["end_soc"], inside[-1], delta=0.002)

    def test_break_even_array(self):
        area = break_even_array_m2(STILL)
        self.assertAlmostEqual(area, 3.455, delta=0.001)
        for extra, falls in ((-0.02, True), (0.02, False)):
            orbits = []
            simulate(replace(STILL, solar_array_area_m2=area + extra, duration_days=4), 600, orbits)
            self.assertEqual(orbits[50]["start_soc"] < orbits[49]["start_soc"] - 1e-9, falls)
        self.assertIsNone(break_even_array_m2(replace(STILL, maximum_charge_w=100)))


class InputTests(unittest.TestCase):
    def test_bad_settings_are_refused(self):
        Config().validate()
        for name in Config.__dataclass_fields__:
            if name == "plane_drift":
                continue
            with self.subTest(name), self.assertRaisesRegex(ValueError, "finite"):
                replace(Config(), **{name: math.nan}).validate()
        for change in ({"initial_soc": 0.1}, {"payload_base_w": -1}, {"communications_extra_w": -1},
                       {"maximum_charge_w": 0}, {"battery_capacity_wh": -1}, {"charge_efficiency": 1.1}):
            with self.subTest(change), self.assertRaises(ValueError):
                replace(Config(), **change).validate()

    def test_command_line(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as out:
            run = subprocess.run([sys.executable, "-m", "orbit", "--out", out, "--duration-days", "5"],
                                 cwd=root, capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertIn("POWER SHORTFALL", run.stdout)
            with open(Path(out, "sizing.csv")) as f:
                rows = list(csv.DictReader(f))
            self.assertTrue(all((float(r["unserved_load_wh"]) > 0) == (float(r["array_area_m2"]) < 3.45) for r in rows))
            with open(Path(out, "orbits.csv")) as f:
                self.assertEqual(len(list(csv.DictReader(f))), 76)
        bad = subprocess.run([sys.executable, "-m", "orbit", "--dt", "nan"], cwd=root, capture_output=True, text=True)
        self.assertEqual(bad.returncode, 2)


if __name__ == "__main__":
    unittest.main()
