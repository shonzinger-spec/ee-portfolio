from dataclasses import replace
from pathlib import Path
import unittest
from unittest import mock

import numpy as np

from fetal_ecg import model
from fetal_ecg.model import (MIN_REGULARITY, Scenario, bandpass, beat_regularity, detect_qrs, fastica,
                             load_scenario, nlms_cancel, run_pipeline, score_qrs)

ROOT = Path(__file__).resolve().parents[1]
CLEAR = load_scenario(ROOT / "examples/high_maternal_crosstalk.json")
NOISY = load_scenario(ROOT / "examples/noisier_mixture.json")
# The filter band and thresholds were chosen on seeds 0-9. These were not looked at.
FRESH_SEEDS = range(100, 120)


def variant(scenario, **changes):
    return Scenario(scenario.name, replace(scenario.config, **changes))


class IcaTests(unittest.TestCase):
    def test_fastica_recovers_two_independent_sources(self):
        rng = np.random.default_rng(9)
        source = np.column_stack([rng.laplace(size=6000), rng.uniform(-1, 1, size=6000)])
        separated, info = fastica(source @ np.array([[1.0, .7, -.2], [.3, -.6, 1.2]]), seed=3)
        self.assertTrue(info["converged"])
        match = np.abs(np.corrcoef(separated.T, source.T)[:2, 2:])
        self.assertGreater(np.min(np.max(match, axis=0)), .99)
        self.assertEqual(set(np.argmax(match, axis=0)), {0, 1})

    def test_fastica_rejects_rank_deficient_input(self):
        x = np.arange(100.0)
        with self.assertRaises(ValueError):
            fastica(np.column_stack([x, 2*x, -x]))


class BuildingBlockTests(unittest.TestCase):
    def test_bandpass_keeps_qrs_band_without_delay(self):
        t = np.arange(2000) / 500
        for hz, low, high in ((0, 0, .01), (.3, 0, .01), (18, .95, 1.05), (60, 0, .02), (100, 0, .02)):
            x = np.cos(2 * np.pi * hz * t)
            y = bandpass(x, 500)[300:-300]
            gain = 2 * np.mean(y * x[300:-300]) if hz else np.max(np.abs(y))
            self.assertTrue(low - .01 <= gain <= high, (hz, gain))

    def test_nlms_removes_reference_leakage(self):
        rng = np.random.default_rng(1)
        ref, wanted = rng.normal(size=20_000), .2 * rng.normal(size=20_000)
        residual, _ = nlms_cancel(wanted + .8 * ref + .3 * np.roll(ref, 2), ref, 8, .02)
        self.assertLess(np.std(residual[-5000:] - wanted[-5000:]), .06)

    def test_qrs_detection_at_fast_rates_and_scoring(self):
        t = np.arange(5000) / 500
        for bpm in (110, 180, 240):
            beats = np.arange(.3, 9.9, 60 / bpm)
            x = sum(np.exp(-.5 * ((t - b) / .012) ** 2) for b in beats)
            found = t[detect_qrs(x, 500)]
            self.assertEqual(len(found), len(beats))
            self.assertLess(np.max(np.abs(found - beats)), .003)

    def test_each_true_beat_is_matched_once(self):
        got = score_qrs(np.array([1.0, 1.02, 3.0]), np.array([1.01, 2.0]))
        self.assertEqual((got["true_positive"], got["false_positive"], got["false_negative"]), (1, 2, 1))
        self.assertAlmostEqual(got["f1"], .4)
        self.assertEqual(score_qrs(np.array([]), np.array([1.0]))["f1"], 0)

    def test_regularity_of_a_beat_and_of_noise(self):
        t = np.arange(10_000) / 500
        beat = sum(np.exp(-.5 * ((t - b) / .012) ** 2) for b in np.arange(.2, 20, 60 / 150))
        score, bpm = beat_regularity(beat, 500)
        self.assertGreater(score, .9)
        self.assertAlmostEqual(bpm, 150, delta=1)
        self.assertLess(beat_regularity(np.random.default_rng(0).normal(size=10_000), 500)[0], .15)
        self.assertEqual(beat_regularity(np.zeros(10_000), 500), (0.0, 0.0))


class PipelineTests(unittest.TestCase):
    def test_clear_scenario_over_fresh_seeds(self):
        for seed in FRESH_SEEDS:
            result = run_pipeline(variant(CLEAR, rng_seed=seed))
            self.assertEqual(result["status"], "OK")
            self.assertGreater(result["separated_qrs_metrics"]["f1"], .95)
            self.assertLess(result["raw_lead_qrs_metrics"]["f1"], .4)
            self.assertAlmostEqual(result["fetal_rate_bpm"], 140, delta=1)
            self.assertGreater(result["fetal_beat_regularity"], 2 * MIN_REGULARITY)

    def test_no_fetal_signal_is_reported_as_none(self):
        for base in (CLEAR, NOISY):
            for seed in FRESH_SEEDS:
                result = run_pipeline(variant(base, rng_seed=seed, fetal_amplitudes=(0.0,) * 4))
                self.assertEqual(result["status"], "NO_RELIABLE_FETAL_BEAT")
                self.assertIsNone(result["fetal_rate_bpm"])
                self.assertLess(result["fetal_beat_regularity"], .2)

    def test_noisy_scenario_is_never_reported_with_a_wrong_rate(self):
        for seed in FRESH_SEEDS:
            result = run_pipeline(variant(NOISY, rng_seed=seed))
            if result["status"] == "OK":
                self.assertAlmostEqual(result["fetal_rate_bpm"], 145, delta=2)
        self.assertEqual(run_pipeline(NOISY)["status"], "NO_RELIABLE_FETAL_BEAT")

    def test_fast_and_slow_fetal_rates(self):
        for bpm in (110.0, 180.0, 205.0, 240.0):
            result = run_pipeline(variant(CLEAR, fetal_rate_bpm=bpm))
            self.assertEqual(result["status"], "OK")
            self.assertAlmostEqual(result["fetal_rate_bpm"], bpm, delta=.012 * bpm)
            self.assertGreater(result["separated_qrs_metrics"]["f1"], .9)

    def test_baseline_wander_does_not_matter(self):
        for wander in (.2, 1.0):
            self.assertGreater(run_pipeline(variant(CLEAR, baseline_wander_amplitude=wander))["separated_qrs_metrics"]["f1"], .95)

    def test_missing_maternal_reference_is_reported(self):
        original = model.generate_signals
        rng = np.random.default_rng(3)
        for reference in (np.zeros(10_000), rng.normal(size=10_000)):
            with mock.patch.object(model, "generate_signals", lambda c: {**original(c), "maternal_reference": reference}):
                result = run_pipeline(CLEAR)
            self.assertEqual(result["status"], "NO_MATERNAL_REFERENCE")
            self.assertIsNone(result["fetal_rate_bpm"])

    def test_adaptive_filter_runs_only_when_maternal_signal_is_left(self):
        result = run_pipeline(CLEAR)
        self.assertFalse(result["lms_applied"])
        self.assertEqual(result["maternal_reference_correlation_after_lms"], result["maternal_reference_correlation_before_lms"])
        original = model.fastica

        def leaky(x, **kwargs):
            sources, info = original(x, **kwargs)
            ref = bandpass(model.generate_signals(CLEAR.config)["maternal_reference"], 500)
            maternal = int(np.argmax([abs(np.corrcoef(s, ref)[0, 1]) for s in sources.T]))
            sources = sources.copy()
            sources[:, 1 - maternal] += .5 * sources[:, maternal]
            return sources, info
        with mock.patch.object(model, "fastica", leaky):
            result = run_pipeline(Scenario("leaky", replace(CLEAR.config, lms_mu=.01)))
        self.assertTrue(result["lms_applied"])
        self.assertLess(result["maternal_reference_correlation_after_lms"], .5 * result["maternal_reference_correlation_before_lms"])

    def test_truth_is_used_only_for_scoring(self):
        original = model.generate_signals

        def without_truth(config):
            signals = original(config)
            return {**signals, "fetal_truth": np.random.default_rng(0).normal(size=10_000), "maternal_truth": np.zeros(10_000),
                    "fetal_r_times_s": np.array([1.0]), "maternal_r_times_s": np.array([1.0])}
        expected = run_pipeline(CLEAR)
        with mock.patch.object(model, "generate_signals", without_truth):
            result = run_pipeline(CLEAR)
        np.testing.assert_array_equal(result["fetal_clean"], expected["fetal_clean"])
        self.assertEqual(result["fetal_rate_bpm"], expected["fetal_rate_bpm"])

    def test_r_waves_point_up(self):
        for seed in range(6):
            result = run_pipeline(variant(CLEAR, rng_seed=seed))
            self.assertGreater(result["fetal_source_truth_correlation"], .3)


if __name__ == "__main__":
    unittest.main()
