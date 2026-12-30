import csv
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

from ci_dsp.model import Config, load_scenario, process_audio, synthetic_audio

ROOT = Path(__file__).resolve().parents[1]
FS = 16_000
T = np.arange(FS // 2) / FS
# Band edges by hand: 250 Hz, then 250*30**((k-0.5)/11) for k = 1..11, then 7500 Hz.
EDGES = [250.0, *(250 * 30 ** ((k - .5) / 11) for k in range(1, 12)), 7500.0]


def tone(hz, amplitude=.1):
    return amplitude * np.sin(2 * np.pi * hz * T)


class BandTests(unittest.TestCase):
    def test_a_tone_lands_in_its_own_band(self):
        for band in range(12):
            hz = (EDGES[band] * EDGES[band + 1]) ** .5
            r = process_audio(tone(hz))
            self.assertTrue(np.all(r["envelopes"].argmax(axis=1) == band), band)
            self.assertAlmostEqual(r["channel_center_frequencies_hz"][band], hz, places=6)

    def test_equal_tones_give_equal_envelopes_in_narrow_and_wide_bands(self):
        # 0.1 amplitude is 0.0707 RMS. These tones sit well inside their bands.
        for hz in (1625, 2200, 3000, 4000, 5500, 7000):
            peak = process_audio(tone(hz))["envelopes"].max(axis=1)
            np.testing.assert_allclose(peak, .1 / 2**.5, rtol=.02)

    def test_the_stronger_high_tone_wins(self):
        r = process_audio(tone(430, .10) + tone(4000, .12), Config(selected_channels=1))
        self.assertEqual(set(r["selected_channels"].ravel()), {9})
        r = process_audio(tone(430, .12) + tone(4000, .10), Config(selected_channels=1))
        self.assertEqual(set(r["selected_channels"].ravel()), {2})

    def test_band_power_adds_up_to_the_signal_power(self):
        x = np.random.default_rng(4).normal(0, .1, FS)
        r = process_audio(x)
        # White noise: the bands hold (7500-250)/8000 of the power.
        self.assertAlmostEqual(np.mean(np.sum(r["envelopes"]**2, axis=1)) / .01, 7250 / 8000, delta=.03)

    def test_sound_outside_the_range_is_ignored(self):
        for x in (np.full(FS, .5), tone(7900, .5)):
            self.assertEqual(len(process_audio(x)["events"]), 0)

    def test_window_keeps_a_tone_from_leaking_into_distant_bands(self):
        env = process_audio(tone(1000, .5))["envelopes"]
        self.assertLess(env[:, [0, 1, 8, 9, 10, 11]].max(), .002)


class SelectionTests(unittest.TestCase):
    def test_the_strongest_bands_are_selected(self):
        rng = np.random.default_rng(2)
        x = np.clip(rng.normal(0, .15, FS), -1, 1)
        for n in (1, 4, 6, 12):
            r = process_audio(x, Config(selected_channels=n, noise_floor=0.0))
            for env, chosen in zip(r["envelopes"], r["selected_channels"]):
                self.assertEqual(chosen.tolist(), sorted(np.argsort(-env)[:n].tolist()))

    def test_faint_noise_and_silence_select_nothing(self):
        for x in (np.zeros(4096), np.random.default_rng(3).normal(0, .003, FS)):
            r = process_audio(x)
            self.assertEqual(len(r["events"]), 0)
            self.assertTrue(np.all(r["selected_channels"] == -1))

    def test_only_bands_with_sound_are_selected(self):
        r = process_audio(tone(3000, .2) + np.random.default_rng(3).normal(0, .003, len(T)))
        self.assertEqual(set(r["selected_channels"].ravel()) - {-1}, {8})


class EventTests(unittest.TestCase):
    def test_levels_follow_the_logarithmic_curve(self):
        for amplitude in (.02, .1, .3):
            r = process_audio(tone(3000, amplitude), Config(selected_channels=1))
            expected = np.log1p(40 * amplitude / 2**.5) / np.log1p(40 * .25)
            np.testing.assert_allclose(r["events"][:, 2], expected, atol=.01)
        loud = process_audio(tone(3000, .9), Config(selected_channels=1))
        self.assertTrue(np.all(loud["events"][:, 2] == 1.0))

    def test_event_times(self):
        # Frame k is complete at 256 + 128k samples; slots are 50 us apart in channel order.
        r = process_audio(synthetic_audio(duration_s=.4))
        self.assertTrue(np.all(np.diff(r["events"][:, 0]) > 0))
        for k in range(r["frame_count"]):
            rows = r["events"][r["events"][:, 3] == k]
            np.testing.assert_allclose(rows[:, 0], (256 + 128*k) / FS + 50e-6 * np.arange(len(rows)))
            chosen = r["selected_channels"][k]
            self.assertEqual(rows[:, 1].tolist(), chosen[chosen >= 0].tolist())
            np.testing.assert_array_equal(rows[:, 2], r["selected_levels_abstract_0_to_1"][k][:len(rows)])
            self.assertTrue(np.all(np.diff(rows[:, 1]) > 0))

    def test_no_frame_uses_later_sound(self):
        x = synthetic_audio(duration_s=.4)
        y = x.copy()
        y[3200:] = 0
        a, b = process_audio(x), process_audio(y)
        ready = a["frame_end_times_s"] <= 3200 / FS
        np.testing.assert_array_equal(a["envelopes"][ready], b["envelopes"][ready])


class InputTests(unittest.TestCase):
    def test_bad_audio_is_refused(self):
        for x in (np.full(512, np.nan), np.full(512, 1.1), np.zeros(255), np.zeros((2, 512))):
            with self.assertRaises(ValueError):
                process_audio(x)

    def test_bad_settings_are_refused(self):
        for changes in (dict(min_frequency_hz=8000, max_frequency_hz=7900), dict(max_frequency_hz=8000.0),
                        dict(event_slot_s=.01), dict(channels=12.0), dict(frame_length=256.5), dict(hop_length=300),
                        dict(selected_channels=13), dict(noise_floor=float("nan")), dict(level_reference=0.0)):
            with self.subTest(changes), self.assertRaises(ValueError):
                Config(**changes)

    def test_channels_that_could_never_respond_are_refused(self):
        for channels in (22, 24):
            with self.assertRaisesRegex(ValueError, "no FFT bin"):
                Config(channels=channels)
            r = process_audio(np.random.default_rng(1).normal(0, .1, FS), Config(channels=channels, frame_length=512))
            self.assertTrue(np.all(r["envelopes"].max(axis=0) > 0))

    def test_command_line_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([sys.executable, "-m", "ci_dsp", "--scenario", str(ROOT / "examples/two_tone.json"),
                            "--output", tmp], cwd=ROOT, check=True, capture_output=True)
            s = load_scenario(ROOT / "examples/two_tone.json")
            r = process_audio(s.signal, s.config)
            rows = list(csv.reader((Path(tmp) / "events.csv").read_text().splitlines()))[1:]
            self.assertEqual(len(rows), len(r["events"]))
            self.assertEqual(json.loads((Path(tmp) / "summary.json").read_text())["abstract_event_count"], len(rows))
            # The three tones lead in turn. 1850 Hz sits on the edge of bands 6 and 7 and its nearest bin is in 7.
            self.assertEqual(set(r["envelopes"].argmax(axis=1)), {2, 7, 9})


if __name__ == "__main__":
    unittest.main()
