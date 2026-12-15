import unittest
from pathlib import Path

import numpy as np

from fetal_ecg.model import (fastica, load_scenario, run_pipeline)


ROOT = Path(__file__).resolve().parents[1]


class IcaTests(unittest.TestCase):
    def test_fastica_recovers_two_uncorrelated_components(self):
        rng = np.random.default_rng(9)
        n = 6000
        a = rng.laplace(size=n)
        b = rng.uniform(-1, 1, size=n)
        source = np.column_stack([a, b])
        mixed = source @ np.array([[1.0, .7, -.2], [.3, -.6, 1.2]])
        separated, info = fastica(mixed, seed=3)
        self.assertTrue(info["converged"])
        self.assertLess(abs(np.corrcoef(separated.T)[0, 1]), .03)

    def test_fastica_rejects_rank_deficient_input(self):
        x = np.arange(100.0)
        with self.assertRaises(ValueError):
            fastica(np.column_stack([x, 2*x, -x]))


class PipelineTests(unittest.TestCase):
    def test_high_crosstalk_separation_improves_fetal_qrs_metrics(self):
        result = run_pipeline(load_scenario(ROOT / "examples/high_maternal_crosstalk.json"))
        self.assertTrue(result["ica_converged"])
        self.assertGreater(result["fetal_source_truth_correlation"], .45)
        self.assertGreater(result["separated_qrs_metrics"]["f1"], .80)
        self.assertGreater(result["separated_qrs_metrics"]["f1"],
                           result["raw_lead_qrs_metrics"]["f1"] + .5)
        self.assertLessEqual(result["maternal_reference_correlation_after_lms"], .05)

    def test_noisier_case_still_improves_over_raw_lead(self):
        result = run_pipeline(load_scenario(ROOT / "examples/noisier_mixture.json"))
        self.assertGreater(result["separated_qrs_metrics"]["f1"], .30)
        self.assertGreater(result["separated_qrs_metrics"]["f1"],
                           result["raw_lead_qrs_metrics"]["f1"])


if __name__ == "__main__":
    unittest.main()
