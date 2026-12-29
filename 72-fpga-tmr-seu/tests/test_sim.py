import unittest
from pathlib import Path

from tmr.sim import every_single_upset, expected_trace, make_stimulus, run_simulation


RTL = Path(__file__).resolve().parents[1] / "rtl" / "tmr_pipeline.v"


class TmrSimulationTests(unittest.TestCase):
    def test_seeded_inputs_are_reproducible(self):
        self.assertEqual(make_stimulus(), make_stimulus())
        self.assertNotEqual(make_stimulus(seed=1), make_stimulus(seed=2))

    def test_fault_free_pipeline_matches_reference(self):
        stimulus = make_stimulus(inject=False)
        rows = run_simulation(RTL, stimulus)
        self.assertEqual([r["voted"] for r in rows], expected_trace(stimulus))

    def test_single_replica_seus_are_corrected(self):
        stimulus = make_stimulus()
        self.assertGreater(sum(c.upset_lane is not None for c in stimulus), 0)
        rows = run_simulation(RTL, stimulus)
        self.assertTrue(all(r["voted"] == r["expected"] for r in rows))
        self.assertGreater(sum(sum(r[f"state_{lane}"] != r["expected"] for lane in "abc") for r in rows), 0)

    def test_every_bit_of_every_replica_is_corrected(self):
        stimulus = every_single_upset()
        rows = run_simulation(RTL, stimulus)
        for cycle, row in zip(stimulus, rows):
            self.assertEqual(row["voted"], row["expected"])
            for lane in range(3):
                mask = cycle.upset_mask if lane == cycle.upset_lane else 0
                self.assertEqual(row[f"state_{'abc'[lane]}"], row["expected"] ^ mask)

    def test_simultaneous_two_replica_fault_exceeds_tmr_guarantee(self):
        rows = run_simulation(RTL, make_stimulus(), fault_case="double")
        wrong = [r["cycle"] for r in rows if r["voted"] != r["expected"]]
        # Voting feeds the wrong value back, so the error never clears.
        self.assertEqual(wrong, list(range(10, len(rows))))

    def test_two_replica_fault_in_different_bits_is_corrected(self):
        rows = run_simulation(RTL, make_stimulus(inject=False), fault_case="double_different_bits")
        self.assertTrue(all(r["voted"] == r["expected"] for r in rows))
        self.assertNotEqual(rows[10]["state_a"], rows[10]["state_b"])

    def test_invalid_event_probability_rejected(self):
        with self.assertRaises(ValueError):
            make_stimulus(event_probability=1.1)


if __name__ == "__main__": unittest.main()
