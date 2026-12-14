"""Traffic generator determinism + monitor statistics and pairing."""

import pytest

from modbus_tcp import (TrafficConfig, generate_traffic, monitor_stream,
                        parse_frame, parse_stream)


@pytest.fixture(scope="module")
def traffic():
    return generate_traffic(TrafficConfig())


def test_generator_deterministic():
    a = generate_traffic(TrafficConfig())
    b = generate_traffic(TrafficConfig())
    assert a.stream == b.stream
    assert a.truth["n_frames"] == b.truth["n_frames"]


def test_all_corruptions_length_preserving(traffic):
    """Framing honesty: every injected fault keeps the MBAP length field
    consistent with the frame's own byte count."""
    for raw, label in zip(traffic.frames, traffic.labels):
        declared = int.from_bytes(raw[4:6], "big") + 6
        assert declared == len(raw), f"frame length broken: {label}"


def test_truth_labels_match_parser(traffic):
    from modbus_tcp.frames import parse_frame
    ok = 0
    for raw, label in zip(traffic.frames, traffic.labels):
        pf = parse_frame(raw)
        got = pf.error_summary() if not pf.valid else (
            "ok_exception" if pf.is_exception else "valid")
        want = label if label != "valid_exception" else "ok_exception"
        ok += got == want
    assert ok == traffic.truth["n_frames"]


def test_monitor_counts_match_truth(traffic):
    rep = monitor_stream(traffic.stream)
    t = traffic.truth
    assert rep.n_frames == t["n_frames"]
    assert rep.pairs_matched == t["pairs"]
    assert rep.exceptions == t["exceptions"]
    errs = {}
    for lb in t["labels"]:
        if lb not in ("valid", "valid_exception"):
            errs[lb] = errs.get(lb, 0) + 1
    assert rep.error_counts == errs


def test_fc_counts_match_truth(traffic):
    rep = monitor_stream(traffic.stream)
    assert rep.fc_counts == traffic.truth["fc_counts"]


def test_empty_stream():
    rep = monitor_stream(b"")
    assert rep.n_frames == 0 and rep.pairs_matched == 0
    frames, skipped = parse_stream(b"")
    assert frames == [] and skipped == 0


def test_resync_skips_leading_ff_garbage(traffic):
    frames_clean, _ = parse_stream(traffic.frames[0] + traffic.frames[1])
    frames_g, skipped = parse_stream(
        b"\xff\xff\xff" + traffic.frames[0] + traffic.frames[1])
    assert len(frames_g) == len(frames_clean) == 2
    assert skipped == 3


def test_truncated_tail_counted(traffic):
    tail = traffic.frames[0][:6]
    frames, skipped = parse_stream(tail)
    assert frames == [] and skipped == len(tail)


def test_invalid_traffic_configs_rejected():
    with pytest.raises(ValueError):
        TrafficConfig(n_transactions=0)
    with pytest.raises(ValueError):
        TrafficConfig(corrupt_frac=1.5)
    with pytest.raises(ValueError):
        TrafficConfig(unit_ids=(0,))
    with pytest.raises(ValueError):
        TrafficConfig(garbage_frac=-0.1)
