import unittest
from pathlib import Path

from tmr.sim import expected_trace, make_stimulus, run_simulation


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

    def test_simultaneous_two_replica_fault_exceeds_tmr_guarantee(self):
        rows = run_simulation(RTL, make_stimulus(), fault_case="double")
        self.assertGreater(sum(r["voted"] != r["expected"] for r in rows), 0)

    def test_invalid_event_probability_rejected(self):
        with self.assertRaises(ValueError):
            make_stimulus(event_probability=1.1)


if __name__ == "__main__": unittest.main()
