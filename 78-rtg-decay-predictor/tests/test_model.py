import csv
import math
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from rtg.model import Config, simulate, state_at_year

CFG = Config()
FRESH = replace(CFG, seebeck_drift_per_year=0, resistance_drift_per_year=0)
CONSTANT = replace(FRESH, seebeck_temp_coeff_per_k=0, resistance_temp_coeff_per_k=0)


class FuelTests(unittest.TestCase):
    def test_activity_by_hand(self):
        # Plutonium-238: 17.1 curies and about 0.57 W of heat per gram.
        row = state_at_year(0, CFG)
        self.assertAlmostEqual(row["activity_ci"] / 4000, 17.12, delta=0.01)
        self.assertAlmostEqual(row["thermal_power_w"] / 4000, 0.5678, delta=0.0005)

    def test_activity_and_heat_halve_at_half_life(self):
        start, half = state_at_year(0, CFG), state_at_year(87.7, CFG)
        self.assertAlmostEqual(half["activity_bq"] / start["activity_bq"], 0.5, places=10)
        self.assertAlmostEqual(half["thermal_power_w"] / start["thermal_power_w"], 0.5, places=10)

    def test_heat_follows_activity_for_any_fuel(self):
        for change in ({"pu238_half_life_years": 44}, {"fuel_mass_kg": 2}, {"decay_energy_mev": 6}):
            cfg = replace(CFG, **change)
            row = state_at_year(3, cfg)
            self.assertAlmostEqual(row["thermal_power_w"], row["activity_bq"] * cfg.decay_energy_mev * 1.602176634e-13, places=6)


class ConverterTests(unittest.TestCase):
    def check_heat_balance(self, cfg, year):
        """Heat in = heat leaking through + heat carried by the current, from volts and ohms."""
        s = state_at_year(year, cfg)
        start = state_at_year(0, cfg)
        def flow(r, conductance):
            amps = r["open_circuit_voltage_v"] / (2 * r["internal_resistance_ohm"])
            pairs_seebeck = cfg.thermocouple_pairs * r["seebeck_v_per_k"]
            return (conductance * r["delta_temperature_k"] + pairs_seebeck * amps * r["hot_junction_k"]
                    - amps**2 * r["internal_resistance_ohm"] / 2)
        conductance = (start["thermal_power_w"] - flow(start, 0)) / start["delta_temperature_k"]
        self.assertAlmostEqual(flow(s, conductance), s["thermal_power_w"], places=6)
        self.assertAlmostEqual(s["electrical_power_w"], s["open_circuit_voltage_v"]**2 / 4 / s["internal_resistance_ohm"], places=8)
        self.assertAlmostEqual(s["waste_heat_w"] + s["electrical_power_w"], s["thermal_power_w"], places=8)
        self.assertAlmostEqual(s["conversion_efficiency"], s["electrical_power_w"] / s["thermal_power_w"], places=12)
        self.assertAlmostEqual(s["carnot_limit"], 1 - s["cold_junction_k"] / s["hot_junction_k"], places=12)

    def test_heat_entering_equals_heat_leaving(self):
        for cfg in (CFG, FRESH, CONSTANT, replace(CFG, initial_electrical_power_w=400, cold_junction_temperature_k=400)):
            for year in (0, 7, 50):
                self.check_heat_balance(cfg, year)

    def test_starting_point(self):
        row = state_at_year(0, CFG)
        self.assertAlmostEqual(row["electrical_power_w"], 120, places=8)
        self.assertAlmostEqual(row["delta_temperature_k"], 600, places=8)
        self.assertAlmostEqual(row["open_circuit_voltage_v"], 128 * 200e-6 * (1 - 2e-4 * 80) * 600, places=8)
        self.assertEqual(row["seebeck_fraction"], 1)

    def test_weak_converter_output_follows_the_square_of_heat(self):
        # With little power taken and constant materials, temperature follows heat exactly.
        row = state_at_year(50, replace(CONSTANT, initial_electrical_power_w=1e-6))
        self.assertAlmostEqual(row["delta_temperature_k"] / 600, row["heat_fraction"], places=7)
        self.assertAlmostEqual(row["electrical_power_fraction"], row["heat_fraction"]**2, places=7)

    def test_material_properties_by_hand(self):
        row = state_at_year(20, CFG)
        offset = 180 + row["delta_temperature_k"] / 2 - 400
        self.assertAlmostEqual(row["seebeck_v_per_k"], 200e-6 * math.exp(-0.016) * (1 - 2e-4 * offset), places=14)
        expected = math.exp(0.03) * (1 + 5e-4 * offset) / (1 + 5e-4 * 80)
        self.assertAlmostEqual(row["internal_resistance_ohm"] / state_at_year(0, CFG)["internal_resistance_ohm"], expected, places=10)

    def test_output_falls_faster_than_heat_even_without_aging(self):
        end = simulate(CFG)[1]
        self.assertLess(end["final_electrical_fraction_without_aging"], end["final_heat_fraction"] - 0.1)
        self.assertLess(end["final_electrical_power_fraction"], end["final_electrical_fraction_without_aging"] - 0.05)
        self.assertAlmostEqual(end["final_heat_fraction"], 0.5 ** (50 / 87.7), places=10)
        self.assertAlmostEqual(end["final_electrical_power_fraction"], 0.4485, delta=0.0001)
        self.assertAlmostEqual(end["final_electrical_fraction_without_aging"], 0.5112, delta=0.0001)


class InputTests(unittest.TestCase):
    def test_last_sample_is_the_end_of_the_mission(self):
        rows, r = simulate(replace(CFG, mission_years=1, sample_interval_years=0.4))
        self.assertEqual([round(x["year"], 9) for x in rows], [0, 0.4, 0.8, 1])
        self.assertEqual(len(simulate(CFG)[0]), 501)

    def test_impossible_converter_is_refused(self):
        with self.assertRaisesRegex(ValueError, "more than"):
            simulate(replace(CFG, initial_electrical_power_w=2200))
        best = replace(CFG, initial_electrical_power_w=1000)
        self.assertLess(state_at_year(0, best)["conversion_efficiency"], state_at_year(0, best)["carnot_limit"])

    def test_bad_settings_are_refused(self):
        for name in Config.__dataclass_fields__:
            with self.subTest(name), self.assertRaisesRegex(ValueError, "finite"):
                state_at_year(1, replace(CFG, **{name: math.nan}))
        for change in ({"cold_junction_temperature_k": -5}, {"fuel_mass_kg": 0}, {"seebeck_drift_per_year": -5},
                       {"thermocouple_pairs": 2.5}, {"resistance_temp_coeff_per_k": 0.01}):
            with self.subTest(change), self.assertRaises(ValueError):
                state_at_year(1, replace(CFG, **change))
        for year in (-1, math.nan):
            with self.assertRaises(ValueError):
                state_at_year(year, CFG)

    def test_command_line(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as out:
            subprocess.run([sys.executable, "-m", "rtg", "--out", out, "--mission-years", "10"], cwd=root, check=True, capture_output=True)
            with open(Path(out, "mission_curve.csv")) as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(float(rows[-1]["year"]), 10)
            self.assertIn("if parts never aged", Path(out, "decay_curve.svg").read_text())
        bad = subprocess.run([sys.executable, "-m", "rtg", "--initial-electric-w", "2200"], cwd=root, capture_output=True, text=True)
        self.assertEqual(bad.returncode, 2)


if __name__ == "__main__":
    unittest.main()
