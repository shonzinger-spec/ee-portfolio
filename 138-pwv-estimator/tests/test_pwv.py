import json
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

import numpy as np

from pwv.model import (analyze, beat_period, causal_moving_average, detect_feet, estimate, generate_waveforms,
                       load_scenario, pair_pulses, upsampled_zero_crossing)

ROOT = Path(__file__).resolve().parents[1]
LOW = load_scenario(ROOT / "examples/low_noise.json")
NOISY = load_scenario(ROOT / "examples/noisy_synchronized.json")
SEEDS = range(5000, 5030)  # not used while choosing the method


def run(scenario, **changes):
    return analyze(replace(scenario, config=replace(scenario.config, **changes)))


class InterpolationTests(unittest.TestCase):
    def test_straight_line_crossing(self):
        x = np.arange(8, dtype=float) - 2.3
        self.assertAlmostEqual(upsampled_zero_crossing(x, 3, 0.0, 16), 2.3, places=6)

    def test_cubic_is_closer_than_linear_on_a_curve(self):
        # sqrt(2) is where t^2 - 2 crosses zero.
        x = np.arange(6, dtype=float)**2 - 2
        self.assertAlmostEqual(upsampled_zero_crossing(x, 2, 0.0, 64), 2**.5, places=3)
        self.assertGreater(abs(upsampled_zero_crossing(x, 2, 0.0, 1) - 2**.5), .05)

    def test_crossing_rejects_bad_requests(self):
        x = np.arange(6, dtype=float) - 2.5
        for signal, index, threshold, factor in ((-x, 3, 0.0, 16), (x, 4, 0.0, 16), (x, 3, 0.0, 0),
                                                 (x, 0, 0.0, 16), (np.full(6, np.nan), 3, 0.0, 16)):
            with self.assertRaises(ValueError):
                upsampled_zero_crossing(signal, index, threshold, factor)


class StageTests(unittest.TestCase):
    def test_moving_average_is_causal(self):
        x = np.zeros(20)
        x[8] = 7
        np.testing.assert_allclose(causal_moving_average(x), [0]*8 + [1]*7 + [0]*5)

    def test_beat_period(self):
        t = np.arange(10_000) / 500
        for period in (.4, .8, 1.5):
            pulses = np.exp(-((t + .3*period) % period) / .1)
            self.assertAlmostEqual(beat_period(pulses, 500), period, delta=.005)
        self.assertIsNone(beat_period(np.exp(-(t % .28) / .1), 500))
        self.assertIsNone(beat_period(np.ones(1000), 500))
        with self.assertRaises(ValueError):
            beat_period(np.full(1000, np.nan), 500)

    def test_foot_is_the_ten_percent_point(self):
        # One pulse each second: 0.1 s straight rise from 0 to 1 starting at 0.5 s.
        t = np.arange(4000) / 1000
        x = np.interp(t % 1, [0, .5, .6, .9, 1], [0, 0, 1, 0, 0])
        feet, peaks = detect_feet(x, 1000, 1.0)
        np.testing.assert_allclose(feet, [.51, 1.51, 2.51, 3.51], atol=2e-4)
        np.testing.assert_array_equal(peaks, [600, 1600, 2600, 3600])

    def test_spike_before_the_pulse_is_not_its_foot(self):
        t = np.arange(4000) / 1000
        x = np.interp(t % 1, [0, .5, .6, .9, 1], [0, 0, 1, 0, 0])
        x[1490] = .2
        np.testing.assert_allclose(detect_feet(x, 1000, 1.0)[0], [.51, 1.51, 2.51, 3.51], atol=2e-4)

    def test_pairing(self):
        p = np.array([0.0, 1.0, 2.0])
        np.testing.assert_allclose(pair_pulses(p, np.array([.2, 1.3, 2.2]), .5), [.2, .3, .2])
        # A missing beat at either site loses that beat and nothing else.
        np.testing.assert_allclose(pair_pulses(p, np.array([.2, 2.2]), .5), [.2, .2])
        np.testing.assert_allclose(pair_pulses(p[[0, 2]], np.array([.2, 1.3, 2.2]), .5), [.2, .2])
        np.testing.assert_allclose(pair_pulses(p[:1], np.array([.1, .4]), .5), [.1])
        self.assertEqual(len(pair_pulses(p, np.array([]), .5)), 0)


class PipelineTests(unittest.TestCase):
    def test_low_noise(self):
        for seed in SEEDS:
            r = run(LOW, rng_seed=seed)
            self.assertGreaterEqual(r["matched_pulse_count"], r["truth_beat_count"] - 1)
            self.assertLess(r["transit_rmse_ms"], 5.5)

    def test_noisy_over_many_records(self):
        results = [run(NOISY, rng_seed=seed) for seed in SEEDS]
        self.assertLess(np.median([r["transit_rmse_ms"] for r in results]), 6.0)
        self.assertLess(max(r["transit_rmse_ms"] for r in results), 12.0)
        self.assertGreaterEqual(min(r["matched_pulse_count"] for r in results), 16)

    def test_every_supported_heart_rate(self):
        for bpm in (30, 45, 100, 133, 150):
            r = run(LOW, heart_rate_bpm=bpm)
            self.assertAlmostEqual(r["beat_period_s"], 60 / bpm, delta=.005)
            self.assertGreaterEqual(r["matched_pulse_count"], r["truth_beat_count"] - 2, bpm)
            self.assertLessEqual(r["matched_pulse_count"], r["truth_beat_count"])
            self.assertLess(r["transit_rmse_ms"], 6.0, bpm)

    def test_short_and_long_delays(self):
        for bpm, delay in ((72, .02), (72, .5), (150, .36)):
            r = run(LOW, heart_rate_bpm=bpm, transit_time_s=delay)
            self.assertGreaterEqual(r["matched_pulse_count"], r["truth_beat_count"] - 2)
            self.assertLess(abs(r["transit_bias_ms"]), 6.0)

    def test_filter_length_follows_the_sample_rate(self):
        for rate in (200.0, 2000.0):
            self.assertLess(run(LOW, sample_rate_hz=rate)["transit_rmse_ms"], 5.5)

    def test_velocity_is_path_over_mean_delay(self):
        r = run(NOISY)
        self.assertAlmostEqual(r["synthetic_velocity_m_s"], .55 / r["mean_transit_time_s"], places=12)
        self.assertAlmostEqual(r["mean_transit_time_s"], float(np.mean(r["transit_times_s"])))
        self.assertAlmostEqual(r["transit_bias_ms"], (r["mean_transit_time_s"] - .18) * 1000)
        self.assertAlmostEqual(r["transit_rmse_ms"]**2,
                               np.mean((np.asarray(r["transit_times_s"]) - .18)**2) * 1e6)

    def test_cubic_and_linear_differ_by_far_less_than_the_error(self):
        r = run(LOW)
        self.assertLess(abs(r["transit_rmse_ms"] - r["linear_sample_transit_rmse_ms"]), .1)

    def test_no_result_without_matching_pulses(self):
        rng = np.random.default_rng(1)
        pulse = generate_waveforms(LOW.config)["carotid"]
        other = generate_waveforms(replace(LOW.config, heart_rate_bpm=100.0))["ppg"]
        noise = rng.normal(0, .05, len(pulse))
        for a, b in ((noise, rng.permutation(noise)), (pulse, noise), (pulse, np.zeros_like(pulse)), (pulse, other)):
            found = estimate(a, b, 500.0)
            self.assertIsNone(found["beat_period_s"])
            self.assertEqual(len(found["transit_times_s"]), 0)

    def test_settings_outside_the_method_are_refused(self):
        for changes in (dict(heart_rate_bpm=151.0), dict(heart_rate_bpm=29.0), dict(transit_time_s=.51),
                        dict(transit_time_s=.9), dict(heart_rate_bpm=150.0, transit_time_s=.37),
                        dict(duration_s=2.0), dict(sample_rate_hz=100.0), dict(upsample_factor=16.5),
                        dict(upsample_factor=0), dict(upsample_factor=200), dict(waveform_noise_sd=float("nan")),
                        dict(waveform_noise_sd=-1.0)):
            with self.subTest(changes), self.assertRaises(ValueError):
                replace(LOW.config, **changes)

    def test_command_line_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([sys.executable, "-m", "pwv", "--scenario", str(ROOT / "examples/low_noise.json"),
                            "--output", tmp], cwd=ROOT, check=True, capture_output=True)
            summary = json.loads((Path(tmp) / "summary.json").read_text())
            lines = (Path(tmp) / "wave_trace.csv").read_text().splitlines()
            self.assertEqual(len(lines), 10_001)
            self.assertEqual(sum(line.endswith(",1") for line in lines), summary["matched_pulse_count"])


if __name__ == "__main__":
    unittest.main()
