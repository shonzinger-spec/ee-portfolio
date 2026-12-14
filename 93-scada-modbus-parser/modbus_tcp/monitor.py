"""Stream monitor: statistics, error categories, TID transaction matching."""

from __future__ import annotations

from dataclasses import dataclass, field

from .frames import parse_stream


@dataclass
class MonitorReport:
    n_frames: int = 0
    n_valid: int = 0
    n_invalid: int = 0
    error_counts: dict = field(default_factory=dict)   # code -> count
    fc_counts: dict = field(default_factory=dict)      # fc -> count
    exceptions: int = 0
    skipped_bytes: int = 0
    pairs_matched: int = 0
    unmatched_responses: int = 0
    unmatched_requests: int = 0
    direction_counts: dict = field(default_factory=dict)

    def error_summary(self) -> str:
        if not self.error_counts:
            return "none"
        return ", ".join(f"{k} {v}" for k, v in
                         sorted(self.error_counts.items(),
                                key=lambda kv: -kv[1]))


def _is_request(pf, open_requests) -> bool:
    """Direction of a frame for pairing purposes, resolved CONTEXTUALLY:
    FC5/FC6 responses are byte-identical to their requests (the device
    echoes them), so a write frame whose TID is already open is the
    response echo, not a second request.  Module-level so the negative
    gate can remove the contextual resolution (mutant M8)."""
    if pf.direction == "request" and pf.function_code in (5, 6) \
            and open_requests.get(pf.tid):
        return False
    return pf.direction == "request"


def monitor_stream(data: bytes) -> MonitorReport:
    """Parse the whole stream and accumulate the monitoring statistics."""
    frames, skipped = parse_stream(data)
    rep = MonitorReport(n_frames=len(frames), skipped_bytes=skipped)
    open_requests = {}                      # tid -> seen request?

    for pf in frames:
        rep.n_valid += 1 if pf.valid else 0
        rep.n_invalid += 0 if pf.valid else 1
        for err in pf.errors:
            rep.error_counts[err] = rep.error_counts.get(err, 0) + 1
        if pf.function_code is not None and not pf.is_exception:
            rep.fc_counts[pf.function_code] = \
                rep.fc_counts.get(pf.function_code, 0) + 1
        rep.exceptions += 1 if pf.is_exception else 0
        rep.direction_counts[pf.direction] = \
            rep.direction_counts.get(pf.direction, 0) + 1

        # transaction pairing: a response/exception closes the open request
        # with the same TID; a request opens one
        if pf.tid is None:
            continue
        if _is_request(pf, open_requests):
            if open_requests.get(pf.tid):
                rep.unmatched_requests += 1
            else:
                open_requests[pf.tid] = True
        else:
            if open_requests.get(pf.tid):
                open_requests[pf.tid] = False
                rep.pairs_matched += 1
            else:
                rep.unmatched_responses += 1
    rep.unmatched_requests = sum(1 for v in open_requests.values() if v)
    return rep
