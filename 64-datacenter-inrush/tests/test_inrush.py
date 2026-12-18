import tempfile
import unittest
from pathlib import Path

from inrush.__main__ import build_deck, metrics, rated_delta_winding_current_a, rated_primary_current_a


class InrushTests(unittest.TestCase):
    def test_three_phase_delta_wye_and_hysteresis(self):
        deck = build_deck(90, 0.8, Path("trace.dat"))
        self.assertEqual(deck.count("lcouple(num_turns=500)"), 3)
        self.assertEqual(deck.count("core(mode=2"), 3)
        self.assertEqual(deck.count("lcouple(num_turns=10.04)"), 3)
        self.assertIn("SIN(0 19516.2 {F} 0 0 90)", deck)
        self.assertIn("out_upper_limit=0.10", deck)

    def test_parameter_validation(self):
        for phase, residual in ((360, 0), (-1, 0), (0, 1.1)):
            with self.assertRaises(ValueError):
                build_deck(phase, residual, Path("x"))

    def test_rating_current(self):
        self.assertAlmostEqual(rated_primary_current_a(), 104.59, places=1)
        self.assertAlmostEqual(rated_delta_winding_current_a(), 60.39, places=1)

    def test_metrics_reject_preclose_only_trace(self):
        with self.assertRaises(RuntimeError):
            metrics([[i / 1000, 1, 1, 1, 1, 1, 1] for i in range(20)], 1.0)


if __name__ == "__main__":
    unittest.main()
