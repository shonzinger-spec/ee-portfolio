import unittest

import numpy as np

from ci_dsp.model import Config, process_audio, synthetic_audio


class PipelineTests(unittest.TestCase):
    def test_frame_shapes_and_event_count_are_bounded(self):
        cfg = Config()
        result = process_audio(synthetic_audio(duration_s=.5), cfg)
        self.assertEqual(result["envelopes"].shape, (result["frame_count"], cfg.channels))
        self.assertEqual(result["selected_channels"].shape,
                         (result["frame_count"], cfg.selected_channels))
        self.assertLessEqual(len(result["events"]), result["frame_count"] * cfg.selected_channels)
        self.assertTrue(np.all((result["selected_levels_abstract_0_to_1"] >= 0)
                               & (result["selected_levels_abstract_0_to_1"] <= 1)))

    def test_n_of_m_selection_contains_the_dominant_tone_band(self):
        fs = 16_000
        t = np.arange(fs // 2) / fs
        x = .3 * np.sin(2*np.pi*1000*t) + .01*np.sin(2*np.pi*3500*t)
        r = process_audio(x)
        for env, chosen in zip(r["envelopes"][2:-2], r["selected_channels"][2:-2]):
            dominant = int(np.argmax(env))
            self.assertIn(dominant, chosen.tolist())

    def test_events_are_strictly_interleaved_in_abstract_time(self):
        r = process_audio(synthetic_audio(duration_s=.4))
        events = r["events"]
        self.assertTrue(np.all(np.diff(events[:, 0]) > 0))
        for frame in np.unique(events[:, 3]).astype(int):
            frame_events = events[events[:, 3] == frame]
            channels = frame_events[:, 1].astype(int)
            self.assertEqual(channels.tolist(), sorted(channels.tolist()))
            self.assertLess(len(frame_events) * Config().event_slot_s,
                            Config().hop_length / Config().sample_rate_hz)

    def test_silence_emits_no_channel_events(self):
        result = process_audio(np.zeros(1024))
        self.assertEqual(len(result["events"]), 0)

    def test_rejects_nonfinite_or_overrange_audio(self):
        with self.assertRaises(ValueError):
            process_audio(np.full(512, np.nan))
        with self.assertRaises(ValueError):
            process_audio(np.full(512, 1.1))

    def test_invalid_frequency_or_slot_configuration_is_rejected(self):
        with self.assertRaises(ValueError):
            Config(min_frequency_hz=8000, max_frequency_hz=7900)
        with self.assertRaises(ValueError):
            Config(event_slot_s=.01)


if __name__ == "__main__":
    unittest.main()
