import csv
import math
import subprocess
import sys
import tempfile
import unittest
from dataclasses import fields, replace
from pathlib import Path

from busway.model import (COPPER_K_W_M_K, STEFAN_BOLTZMANN, Config, Rack, airflow_profile_m_s, ambient_c,
                          copper_resistance_ohm_m, default_racks, downstream_current_a, powers_by_node,
                          rack_power_kw, sensitivity, simulate, step_temperature_c, summarize)

DAY = 86400.0
STEADY = Config(ambient_swing_c=0.0, airflow_min_m_s=1.0, airflow_max_m_s=1.0)  # h = 13 W/m2K, UA = 7.8 W/mK


def run(temperature, current, cfg, seconds, start=0.0):
    for n in range(round(seconds / cfg.dt_s)):
        temperature = step_temperature_c(temperature, current, start + n * cfg.dt_s, cfg)
    return temperature


class BuswayThermalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = Config(dx_m=1.0, dt_s=20.0)
        cls.times, cls.temps, cls.currents = simulate(cls.cfg)

    def test_resistance_by_hand(self):
        # 2000 mm2 of copper: 8.62 microohm per metre at 20 C.
        self.assertAlmostEqual(copper_resistance_ohm_m(20, Config()), 8.62e-6, delta=1e-12)
        self.assertAlmostEqual(copper_resistance_ohm_m(90, Config()), 8.62e-6 * (1 + .00393 * 70), delta=1e-12)
        self.assertAlmostEqual(copper_resistance_ohm_m(20, Config(ac_resistance_ratio=1.2)), 1.2 * 8.62e-6, delta=1e-12)

    def test_each_section_carries_the_racks_beyond_it(self):
        cfg = Config(length_m=10, dx_m=1.0, rack_spacing_m=5.0)
        loads = [0.0] * 11
        loads[3], loads[8] = 100e3, 50e3
        amps = downstream_current_a(loads, cfg)
        per_kw = 1000 / (math.sqrt(3) * 415 * .98)
        for i, kw in enumerate([150] * 4 + [50] * 5 + [0] * 2):
            self.assertAlmostEqual(amps[i], kw * per_kw, places=6)

    def test_racks_are_placed_and_uneven(self):
        racks = default_racks(Config())
        self.assertEqual([r.position_m for r in racks], [2.5 + 5 * i for i in range(12)])
        self.assertGreater(max(r.nominal_kw for r in racks), 1.5 * min(r.nominal_kw for r in racks))
        loads = powers_by_node(racks, 0.0, Config())
        self.assertEqual([i for i, p in enumerate(loads) if p], [5 + 10 * i for i in range(12)])
        self.assertAlmostEqual(sum(loads), 1000 * sum(rack_power_kw(r, 0.0) for r in racks), places=3)

    def test_profiles_repeat_every_day(self):
        rack = Rack(2.5, 200.0, 1.42)
        self.assertGreater(rack_power_kw(rack, 14.4 * 3600), 1.2 * rack_power_kw(rack, 3 * 3600))
        for hour in (0.0, 8.0, 14.4, 23.9):
            for day in (-1, 1, 3):
                t, shifted = hour * 3600, hour * 3600 + day * DAY
                self.assertAlmostEqual(rack_power_kw(rack, t), rack_power_kw(rack, shifted), places=8)
                self.assertAlmostEqual(ambient_c(t, Config()), ambient_c(shifted, Config()), places=8)
                self.assertAlmostEqual(airflow_profile_m_s(20, t, Config()), airflow_profile_m_s(20, shifted, Config()), places=8)

    def test_uniform_heating_reaches_the_hand_calculated_temperature(self):
        # 3 I2 R(T) = UA (T - 26), with R rising with temperature.
        amps, r20 = 3000.0, 8.62e-6
        a = 3 * amps**2 * r20
        expected = (a * (1 - .00393 * 20) + 7.8 * 26) / (7.8 - a * .00393)
        cfg = replace(STEADY, length_m=10, dx_m=1.0)
        final = run([26.0] * 11, [amps] * 11, cfg, 12 * 3600)
        for t in final:
            self.assertAlmostEqual(t, expected, delta=.01)
        self.assertGreater(expected, 55)

    def test_cooling_follows_the_time_constant(self):
        cfg = replace(STEADY, length_m=10, dx_m=1.0, dt_s=1.0)
        tau = .006 * 8960 * 385 / 7.8
        final = run([80.0] * 11, [0.0] * 11, cfg, round(tau))
        self.assertAlmostEqual(final[5], 26 + 54 * math.exp(-round(tau) / tau), delta=.02)

    def test_heat_spreads_along_the_bars_at_the_right_rate(self):
        # A cosine with insulated ends keeps its shape and fades at a known rate.
        cfg = replace(STEADY, length_m=2, dx_m=.05, dt_s=1.0)
        shape = [math.cos(math.pi * i * .05 / 2) for i in range(41)]
        final = run([26 + 10 * s for s in shape], [0.0] * 41, cfg, 2000)
        capacity = .006 * 8960 * 385
        rate = (7.8 + .006 * COPPER_K_W_M_K * (math.pi / 2) ** 2) / capacity
        for t, s in zip(final, shape):
            self.assertAlmostEqual(t, 26 + 10 * s * math.exp(-rate * 2000), delta=.01)

    def test_airflow_and_radiation_by_hand(self):
        cfg = replace(STEADY, length_m=10, dx_m=1.0, dt_s=1.0, emissivity=.5)
        capacity = .006 * 8960 * 385
        loss = .6 * ((5 + 8) * 54 + .5 * STEFAN_BOLTZMANN * (353.15**4 - 299.15**4))
        self.assertAlmostEqual(run([80.0] * 11, [0.0] * 11, cfg, 1)[4], 80 - loss / capacity, places=6)
        calm = replace(cfg, emissivity=0.0, airflow_min_m_s=.25, airflow_max_m_s=.25)
        self.assertAlmostEqual(run([80.0] * 11, [0.0] * 11, calm, 1)[4], 80 - .6 * 9 * 54 / capacity, places=6)

    def test_heat_in_equals_heat_out_over_a_repeating_day(self):
        cfg, produced, lost = self.cfg, 0.0, 0.0
        for t, temps, amps in zip(self.times[:-1], self.temps, self.currents):
            for i in range(cfg.nodes):
                share = .5 if i in (0, cfg.nodes - 1) else 1.0
                produced += share * 3 * amps[i] ** 2 * copper_resistance_ohm_m(temps[i], cfg)
                h = 5 + 8 * math.sqrt(airflow_profile_m_s(i * cfg.dx_m, t, cfg))
                lost += share * .6 * h * (temps[i] - ambient_c(t, cfg))
        self.assertAlmostEqual(produced / lost, 1.0, delta=2e-3)

    def test_day_starts_and_ends_alike(self):
        self.assertEqual((self.times[0], self.times[-1]), (0.0, DAY))
        for first, last in zip(self.temps[0], self.temps[-1]):
            self.assertAlmostEqual(first, last, delta=.01)
        self.assertGreater(self.temps[0][0], 45)

    def test_second_day_repeats_the_first(self):
        cfg = replace(self.cfg, duration_s=2 * DAY)
        times, temps, currents = simulate(cfg)
        peaks = [max(max(row) for t, row in zip(times, temps) if lo <= t < lo + DAY) for lo in (0, DAY)]
        self.assertAlmostEqual(peaks[0], peaks[1], delta=.01)

    def test_peak_does_not_depend_on_the_grid(self):
        peak = summarize(self.times, self.temps, self.currents, self.cfg)
        fine = Config(dt_s=5.0)
        finer = summarize(*simulate(fine), fine)
        self.assertAlmostEqual(peak["peak_temperature_c"], finer["peak_temperature_c"], delta=.15)
        self.assertEqual(finer["peak_temperature_position_m"], 0)
        self.assertAlmostEqual(finer["peak_temperature_time_h"], 14.9, delta=.1)
        self.assertAlmostEqual(finer["peak_temperature_c"], 90.18, delta=.02)

    def test_summary_finds_the_peak(self):
        cfg = Config(length_m=2, dx_m=1.0)
        s = summarize([0.0, 3600.0], [[20, 30, 25], [21, 28, 41]], [[9, 5, 1], [8, 4, 1]], cfg)
        self.assertEqual((s["peak_temperature_c"], s["peak_temperature_position_m"], s["peak_temperature_time_h"]), (41, 2.0, 1.0))
        self.assertEqual((s["peak_inlet_current_a"], s["final_inlet_current_a"], s["rise_over_hottest_ambient_c"]), (9, 8, 12))

    def test_sensitivity_moves_the_right_way(self):
        rows = dict(sensitivity(replace(self.cfg, length_m=20)))
        base = rows["as modeled"]
        self.assertGreater(rows["AC resistance 30% higher"], rows["AC resistance 10% higher"])
        self.assertGreater(rows["AC resistance 10% higher"], base)
        self.assertGreater(rows["half the airflow"], base)
        self.assertLess(rows["radiation from painted surfaces, emissivity 0.9"], rows["radiation from bare copper, emissivity 0.1"])
        self.assertLess(rows["radiation from bare copper, emissivity 0.1"], base)

    def test_overheating_stops_the_run(self):
        with self.assertRaisesRegex(RuntimeError, "guardrail"):
            simulate(Config(dx_m=1.0, dt_s=20.0, seed_load_kw=600.0))

    def test_bad_settings_are_refused(self):
        for field in fields(Config):
            with self.assertRaisesRegex(ValueError, "finite"):
                simulate(replace(Config(), **{field.name: math.nan}))
        for changes, message in (({"dx_m": .01, "dt_s": 10}, "unstable"), ({"dx_m": .7}, "multiple"), ({"power_factor": 1.2}, "power_factor"),
                                 ({"emissivity": 1.5}, "emissivity"), ({"ac_resistance_ratio": .9}, "at least 1"), ({"warm_up_days": -1}, "whole number"),
                                 ({"airflow_max_m_s": .1}, "reversed"), ({"seed_load_kw": -5.0}, "positive"), ({"duration_s": 7.0}, "multiple")):
            changed = replace(Config(), **changes)
            with self.assertRaisesRegex(ValueError, message):
                simulate(changed) if "duration_s" in changes else changed.validate()
        with self.assertRaisesRegex(ValueError, "sample_interval_s"):
            simulate(Config(duration_s=60.0), math.nan)

    def test_command_line(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([sys.executable, "-m", "busway", "--out", tmp, "--duration-hours", "1", "--dt", "20", "--dx", "2.5"],
                           cwd=root, check=True, capture_output=True)
            rows = list(csv.reader((Path(tmp) / "temperature.csv").read_text().splitlines()))
            self.assertEqual((len(rows), len(rows[0])), (62, 51))
            self.assertEqual(len(list(csv.reader((Path(tmp) / "sensitivity.csv").read_text().splitlines()))), 7)
            self.assertIn(">50 m<", (Path(tmp) / "temperature_heatmap.svg").read_text())


if __name__ == "__main__":
    unittest.main()
