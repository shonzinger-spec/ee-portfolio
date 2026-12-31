import csv
import math
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from microgrid.__main__ import run
from microgrid.model import Config, simulate, summarize

NO_ENGINES = Config(generator_start_offsets_s=(100.0, 100.0))


class FlywheelMicrogridTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = simulate()
        cls.result = summarize(cls.rows)

    def test_energy_by_hand(self):
        # 6000 rpm = 628.3185 rad/s; 60 * 628.3185**2 = 23.68705 MJ. 3600 rpm holds 36% of it.
        self.assertAlmostEqual(Config().initial_energy_j / 1e6, 23.68705, places=4)
        self.assertAlmostEqual(Config().minimum_energy_j / Config().initial_energy_j, 0.36)
        self.assertAlmostEqual(self.rows[0].flywheel_rpm, 6000)

    def test_rotor_energy_accounts_for_power_and_loss(self):
        out = sum(max(0.0, r.flywheel_power_mw) for r in self.rows[:-1]) * 0.001
        back = sum(max(0.0, -r.flywheel_power_mw) for r in self.rows[:-1]) * 0.001
        change = self.rows[-1].flywheel_energy_mj - self.rows[0].flywheel_energy_mj
        self.assertAlmostEqual(change, back * 0.94 - out / 0.94, places=6)

    def test_frequency_follows_the_swing_equation(self):
        for a, b in list(zip(self.rows, self.rows[1:]))[::37]:
            dev = a.bus_frequency_hz - 60
            surplus = a.generator_power_mw + a.flywheel_power_mw - 2.0 - 0.05 * dev
            self.assertAlmostEqual((b.bus_frequency_hz - a.bus_frequency_hz) / 0.001, 60 / (2 * 4 * 5) * surplus, places=6)

    def test_first_moments(self):
        # Nothing supplies the load at the instant of loss; then power rises no faster than its limit.
        self.assertEqual(self.rows[0].uncovered_load_mw, 2.0)
        rates = [(b.flywheel_power_mw - a.flywheel_power_mw) / 0.001 for a, b in zip(self.rows, self.rows[1:])]
        self.assertLessEqual(max(map(abs, rates)), 100.0 + 1e-6)
        slow = simulate(replace(Config(), flywheel_power_slew_mw_s=20.0), duration_s=0.2)
        self.assertAlmostEqual(max(b.flywheel_power_mw - a.flywheel_power_mw for a, b in zip(slow, slow[1:])) / 0.001, 20.0, places=6)
        self.assertLess(self.rows[150].uncovered_load_mw, 0.05)

    def test_default_sequence(self):
        r = self.result
        self.assertAlmostEqual(r["first_generator_sync_s"], 4.001, places=6)
        self.assertAlmostEqual(r["second_generator_sync_s"], 5.001, places=6)
        self.assertGreater(r["min_bus_frequency_hz"], 59.8)
        self.assertLess(r["max_bus_frequency_hz"], 60.1)
        self.assertAlmostEqual(r["final_bus_frequency_hz"], 60.0, delta=0.001)
        self.assertTrue(math.isnan(r["bus_trip_time_s"]))
        # 0.75 s to pick up 2.5 MW.
        early = next(x for x in self.rows if x.time_s >= 4.001 + 0.3)
        self.assertAlmostEqual(early.generator_power_mw, 1.0, delta=0.01)

    def test_flywheel_is_recharged_from_spare_engine_power(self):
        self.assertGreater(self.result["final_flywheel_rpm"], 5990)
        self.assertLessEqual(max(r.flywheel_rpm for r in self.rows), 6000 + 1e-6)
        self.assertAlmostEqual(min(r.flywheel_power_mw for r in self.rows), -0.4, places=6)
        full = simulate(replace(Config(), load_mw=2.5, generator_start_offsets_s=(0.5, 100.0)))
        self.assertGreater(min(r.flywheel_power_mw for r in full), -0.1)  # one full engine has nothing to spare
        self.assertLessEqual(max(r.generator_power_mw for r in full), 2.5 + 1e-9)

    def test_engines_connect_from_any_starting_angle(self):
        for dt in (0.002, 0.01):
            for angle in range(-180, 181, 30):
                rows = simulate(duration_s=9, dt_s=dt, initial_generator_phases_deg=(angle, -angle))
                r = summarize(rows)
                # Turning 170 degrees at 0.5 Hz takes about 1 s, plus the ramp and final approach.
                self.assertLess(r["first_generator_sync_s"], 6.2, (angle, dt))
                self.assertLess(r["second_generator_sync_s"], 7.2, (angle, dt))

    def test_breaker_waits_for_phase_and_frequency(self):
        def closes(angle=90.0, **kw):
            cfg = replace(Config(), generator_count=1, generator_start_offsets_s=(0.5,), **kw)
            return summarize(simulate(cfg, duration_s=7, initial_generator_phases_deg=(angle,)))["first_generator_sync_s"]
        wide_phase = closes(sync_phase_limit_deg=60.0)
        wide_both = closes(sync_phase_limit_deg=60.0, sync_frequency_limit_hz=1.0)
        self.assertGreater(closes(), wide_phase + 0.05)
        self.assertGreater(wide_phase, wide_both + 0.05)
        self.assertAlmostEqual(closes(9.9), 4.001, places=6)
        self.assertGreater(closes(10.1), 4.0015)
        self.assertGreater(closes(-10.1), 4.0015)

    def test_no_engine_means_a_trip_not_an_endless_run(self):
        rows = simulate(NO_ENGINES)
        r = summarize(rows)
        # 15.16 MJ usable at 94% feeds 2 MW for 7.13 s, then 3 Hz is lost in about 1 s.
        self.assertAlmostEqual(r["bus_trip_time_s"], 15.1597 * 0.94 / 2 + 1.0, delta=0.1)
        self.assertGreaterEqual(r["min_flywheel_rpm"], 3600 - 1e-6)
        self.assertGreaterEqual(r["min_bus_frequency_hz"], 57.0)
        last = rows[-1]
        self.assertEqual((last.bus_frequency_hz, last.flywheel_power_mw, last.generator_power_mw), (0.0, 0.0, 0.0))
        self.assertEqual(last.uncovered_load_mw, 2.0)

    def test_overload_trips(self):
        r = summarize(simulate(replace(Config(), load_mw=4.0)))
        # 1.5 MW short: 2.25 Hz/s, so 3 Hz takes about 1.3 s.
        self.assertAlmostEqual(r["bus_trip_time_s"], 1.35, delta=0.1)
        self.assertEqual(r["generators_synchronized"], 0)
        rows = simulate(replace(Config(), load_mw=2.6, bus_trip_hz=20.0), duration_s=3)
        self.assertAlmostEqual(max(x.flywheel_power_mw for x in rows), 2.5, places=3)

    def test_result_does_not_depend_on_the_time_step(self):
        fine, coarse = summarize(simulate(dt_s=0.0005)), summarize(simulate(dt_s=0.005))
        self.assertAlmostEqual(fine["min_bus_frequency_hz"], coarse["min_bus_frequency_hz"], delta=0.01)
        self.assertAlmostEqual(fine["min_flywheel_rpm"], coarse["min_flywheel_rpm"], delta=5)

    def test_invalid_settings_rejected(self):
        for name in ("load_mw", "flywheel_max_power_mw", "converter_tau_s", "nominal_hz", "flywheel_inertia_kgm2",
                     "sync_phase_limit_deg", "bus_trip_hz", "converter_efficiency"):
            for value in (math.nan, math.inf, -1.0, 0.0):
                with self.subTest(name=name, value=value), self.assertRaises(ValueError):
                    simulate(replace(Config(), **{name: value}))
        for changes in (dict(converter_efficiency=1.1), dict(flywheel_min_rpm=6000.0), dict(generator_count=3),
                        dict(generator_start_offsets_s=(-1.0, 0.0)), dict(generator_start_offsets_s=(math.nan, 0.0))):
            with self.subTest(changes), self.assertRaises(ValueError):
                simulate(replace(Config(), **changes))
        for kw in (dict(dt_s=0.02), dict(dt_s=0), dict(duration_s=math.nan), dict(initial_generator_phases_deg=(0.0,)),
                   dict(initial_generator_phases_deg=(0.0, math.nan))):
            with self.subTest(kw), self.assertRaises(ValueError):
                simulate(**kw)

    def test_exported_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            summary = run(Path(tmp), 2.0, 0.001)
            rows = list(csv.DictReader((Path(tmp) / "transient.csv").read_text().splitlines()))
            self.assertEqual(len(rows), 401)
            self.assertAlmostEqual(float(rows[-1]["time_s"]), 2.0)
            saved = dict(csv.reader((Path(tmp) / "summary.csv").read_text().splitlines()))
            self.assertAlmostEqual(float(saved["min_bus_frequency_hz"]), summary["min_bus_frequency_hz"], places=5)


if __name__ == "__main__":
    unittest.main()
