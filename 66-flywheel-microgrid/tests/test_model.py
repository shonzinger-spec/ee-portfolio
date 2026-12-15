import unittest

from microgrid.model import Config, simulate, summarize


class FlywheelMicrogridTests(unittest.TestCase):
    def test_rotational_energy_and_rpm_limits(self):
        cfg = Config()
        rows = simulate(cfg, duration_s=0.5, dt_s=0.001)
        self.assertGreater(cfg.usable_energy_j, 0)
        self.assertLessEqual(min(x.flywheel_rpm for x in rows), cfg.flywheel_initial_rpm)
        self.assertGreaterEqual(min(x.flywheel_rpm for x in rows), cfg.flywheel_min_rpm)
        self.assertGreater(rows[0].flywheel_energy_mj, rows[-1].flywheel_energy_mj)

    def test_fast_flywheel_support_limits_initial_deficit(self):
        rows = simulate(duration_s=0.5, dt_s=0.001)
        self.assertGreater(max(x.flywheel_power_mw for x in rows), 1.5)
        self.assertLess(next(x.uncovered_load_mw for x in rows if x.time_s >= 0.05), 0.05)

    def test_generator_sync_is_interlocked(self):
        rows = simulate(duration_s=12, dt_s=0.001)
        sync = [x for x in rows if x.generator_count_synchronized]
        self.assertTrue(sync)
        self.assertGreater(sync[0].time_s, 3.5)
        self.assertLessEqual(max(x.generator_count_synchronized for x in rows), 2)
        self.assertEqual(max(x.generator_count_synchronized for x in rows), 2)

    def test_out_of_phase_machine_is_held_open(self):
        rows = simulate(duration_s=4.5, dt_s=0.001, initial_generator_phases_deg=(90.0, -140.0))
        self.assertEqual(max(x.generator_count_synchronized for x in rows), 0)

    def test_frequency_stays_within_operating_band(self):
        result = summarize(simulate(duration_s=12, dt_s=0.001))
        self.assertGreater(result["min_bus_frequency_hz"], 59.0)
        self.assertLess(result["max_bus_frequency_hz"], 61.0)

    def test_invalid_timestep_rejected(self):
        with self.assertRaises(ValueError):
            simulate(duration_s=1, dt_s=0.02)


if __name__ == "__main__":
    unittest.main()
