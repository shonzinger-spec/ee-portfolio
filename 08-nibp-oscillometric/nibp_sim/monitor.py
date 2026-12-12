"""The automated NIBP monitor: closed-loop cuff cycle, safety stops and re-inflation logic.

One measurement runs as a state machine sampled at fs_hz (phases: inflate -> hold -> deflate
-> exhaust), with the plant (cuff.py) advanced every sample and the monitor reacting to the
*sampled* pressure (the same value a real monitor's controller and safety logic see):

  INFLATE   pump on, valve closed, until the inflation target is reached. Safety stops:
            - cuff pressure at or above OVERPRESSURE_LIMIT_MMHG: pump off, fast exhaust,
              abort with OVERPRESSURE (IEC 80601-2-30 style overpressure protection);
            - inflation not finished within INFLATION_TIMEOUT_S (a leak that bleeds as fast
              as the pump fills): abort with LEAK.
  HOLD      pump off, valve closed, HOLD_S s (tissue creep settles; the trace shows the
            post-inflation pressure decay).
  DEFLATE   servo bleed at DEFLATION_RATE_MMHG_S. Supervision, after RATE_CHECK_DELAY_S:
            - deflation faster than RATE_MAX_MMHG_S: abort with LEAK;
            - deflation slower than RATE_MIN_MMHG_S for longer than KINK_CONFIRM_S: abort
              with KINKED_HOSE;
            - cuff pressure at or below BLEED_STOP_MMHG: measurement data complete.
  EXHAUST   fast dump of the remaining pressure.

A cycle may last at most MAX_CYCLE_TIME_S (maximum cycle time), then aborts with TIMEOUT.

If the first deflation shows strong oscillations at the top (the artery was never occluded,
typical when the patient's systolic pressure is above the inflation target), the monitor
re-inflates to target + REINFLATE_EXTRA_MMHG (capped at MAX_TARGET_MMHG) once and flags
REINFLATED; the final reading comes from the second cycle.

The servo controller: every control step the measured deflation rate is compared with the
command and the valve conductance is corrected by an integral term around a feedforward
conductance G_ff = RATE * C_total(P) / P (equations (8)-(9) inverted, so the nominal cuff
model alone nearly achieves the commanded rate). A rate above the command means the valve is
too open (creep or a leak is helping), so the correction closes it:

    G = clip(G_ff - G_TRIM_PER_MMHG_S * integral(rate_err), 0, VALVE_G_MAX)             (18)
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

import numpy as np

from . import analyze, cuff, physiology
from .analyze import CharacteristicRatios, NibpResult, Status

# --- phases recorded in the trace ---
PHASE_IDLE, PHASE_INFLATE, PHASE_HOLD, PHASE_DEFLATE, PHASE_EXHAUST = 0, 1, 2, 3, 4
PHASE_NAMES = ("idle", "inflate", "hold", "deflate", "exhaust")

# --- servo controller (equation 18) ---
SERVO_CONTROL_PERIOD_S = 0.2
SERVO_RATE_WINDOW_S = 2.5        # least-squares rate window (covers ~3 beats: beat ripple averages out)
SERVO_TRIM_PER_MMHG_S = 0.004    # mL/(s mmHg) per (mmHg/s) of rate error, integral gain
SERVO_TRIM_MIN = -0.01           # anti-windup clamp on the integral trim


@dataclass(frozen=True)
class MonitorConfig:
    """Device settings and safety limits (validation raises ValueError on nonsense)."""

    fs_hz: float = 50.0
    inflation_target_mmhg: float = 165.0
    reinflate_extra_mmhg: float = 60.0
    max_target_mmhg: float = 280.0
    overpressure_limit_mmhg: float = 300.0     # IEC 80601-2-30 style adult limit (shape only)
    max_cycle_time_s: float = 120.0
    inflation_timeout_s: float = 20.0
    hold_s: float = 2.0
    deflation_rate_mmhg_s: float = 3.0
    bleed_stop_mmhg: float = 28.0
    rate_max_mmhg_s: float = 6.0
    rate_min_mmhg_s: float = 1.2
    rate_check_delay_s: float = 2.0
    kink_confirm_s: float = 8.0
    ratios: CharacteristicRatios = field(default_factory=CharacteristicRatios)
    allow_reinflate: bool = True

    def __post_init__(self):
        if not 20.0 <= self.fs_hz <= 500.0:
            raise ValueError("sample rate outside 20-500 Hz")
        if not 60.0 <= self.inflation_target_mmhg <= 290.0:
            raise ValueError("inflation target outside 60-290 mmHg")
        if self.reinflate_extra_mmhg < 0 or self.max_target_mmhg < self.inflation_target_mmhg:
            raise ValueError("re-inflate settings inconsistent")
        if not 150.0 <= self.overpressure_limit_mmhg <= 350.0:
            raise ValueError("overpressure limit outside 150-350 mmHg")
        if self.overpressure_limit_mmhg <= self.inflation_target_mmhg:
            raise ValueError("overpressure limit must exceed the inflation target")
        if self.max_cycle_time_s <= 0 or self.inflation_timeout_s <= 0 or self.hold_s < 0:
            raise ValueError("timings must be positive")
        if not 0.5 <= self.deflation_rate_mmhg_s <= 10.0:
            raise ValueError("deflation rate outside 0.5-10 mmHg/s")
        if not 5.0 <= self.bleed_stop_mmhg <= 60.0:
            raise ValueError("bleed stop outside 5-60 mmHg")
        if self.rate_max_mmhg_s <= self.deflation_rate_mmhg_s:
            raise ValueError("leak limit must exceed the commanded deflation rate")
        if self.rate_min_mmhg_s >= self.deflation_rate_mmhg_s:
            raise ValueError("kink limit must be below the commanded deflation rate")
        if self.kink_confirm_s <= 0 or self.rate_check_delay_s < 0:
            raise ValueError("detection windows must be positive")


@dataclass
class Trace:
    """Recorded samples of one measurement (sensor values, phase per sample, events)."""

    time_s: np.ndarray
    pressure_mmhg: np.ndarray
    phase: np.ndarray
    fs_hz: float
    events: list = field(default_factory=list)
    max_pressure_mmhg: float = 0.0

    def mask(self, phase: int) -> np.ndarray:
        return self.phase == phase


def concat_traces(traces: list) -> Trace:
    """Join the traces of consecutive cycles of one measurement (for figures)."""
    offset = 0.0
    times, pressures, phases, events = [], [], [], []
    for tr in traces:
        times.append(tr.time_s + offset)
        pressures.append(tr.pressure_mmhg)
        phases.append(tr.phase)
        events.extend((t + offset, code, detail) for t, code, detail in tr.events)
        offset = float(times[-1][-1]) + 1.0 / tr.fs_hz
    return Trace(np.concatenate(times), np.concatenate(pressures),
                 np.concatenate(phases), traces[0].fs_hz, events,
                 max(tr.max_pressure_mmhg for tr in traces))


class _Servo:
    """Bleed-valve servo for the DEFLATE phase (equation 18).

    The feedforward conductance already achieves the commanded rate for the nominal cuff
    model; the integral trim only cancels what the model cannot know (tissue creep, small
    leaks the valve can still compensate) and works with the sign that closes the valve when
    the measured rate is too fast. The measured rate is a least-squares slope over
    SERVO_RATE_WINDOW_S of bladder pressure - long enough that the heartbeat's ripple
    averages out - and the trim steps once per control period with an anti-windup clamp.
    """

    def __init__(self, config: MonitorConfig):
        self.config = config
        self.trim = 0.0
        self._window: deque = deque()
        self._last_control_t = -np.inf
        self._rate_mmhg_s = config.deflation_rate_mmhg_s
        self.updates = 0                # number of rate readings taken (one per control window)

    def observe(self, t_s: float, pressure_mmhg: float) -> None:
        """Feed one sample; updates the integral trim once per control period."""
        self._window.append((t_s, pressure_mmhg))
        while self._window and t_s - self._window[0][0] > SERVO_RATE_WINDOW_S:
            self._window.popleft()
        if t_s - self._last_control_t < SERVO_CONTROL_PERIOD_S:
            return
        self._last_control_t = t_s
        if len(self._window) >= 10:
            t_win = np.fromiter((t for t, _ in self._window), dtype=float, count=len(self._window))
            p_win = np.fromiter((p for _, p in self._window), dtype=float, count=len(self._window))
            rate = float(np.polyfit(t_win, p_win, 1)[0])   # mmHg/s, negative while deflating
            self._rate_mmhg_s = -rate
            self.updates += 1
            self.trim = float(np.clip(
                self.trim - SERVO_TRIM_PER_MMHG_S
                * (self._rate_mmhg_s - self.config.deflation_rate_mmhg_s) * SERVO_CONTROL_PERIOD_S,
                SERVO_TRIM_MIN, cuff.VALVE_G_MAX))

    def conductance(self, pressure_mmhg: float) -> float:
        """Valve conductance command for the current pressure."""
        g_ff = (self.config.deflation_rate_mmhg_s
                * float(cuff.cuff_compliance_ml_mmhg(pressure_mmhg)) / max(pressure_mmhg, 1.0))
        return float(np.clip(g_ff + self.trim, 0.0, cuff.VALVE_G_MAX))

    @property
    def rate_mmhg_s(self) -> float:
        return self._rate_mmhg_s


def _sensor_sample(true_mmhg: float, rng: np.random.Generator) -> float:
    """One sensor reading: noise + quantisation (cuff.py sensor model, scalar form)."""
    noisy = true_mmhg + rng.normal(0.0, cuff.SENSOR_NOISE_SD_MMHG)
    return float(round(noisy / cuff.ADC_STEP_MMHG) * cuff.ADC_STEP_MMHG)


def _deflate_start_s(events: list) -> float:
    for t, code, _ in events:
        if code == "DEFLATE_START":
            return t
    return 0.0


def run_cycle(subject: physiology.Subject, config: MonitorConfig, rng: np.random.Generator,
              faults: cuff.Faults, schedule: physiology.BeatSchedule):
    """One inflate/deflate cycle of the closed loop.

    Returns (trace, envelope_mmhg, result, events): the recorded sensor trace, the
    oscillation envelope of the whole trace, and the analysis of the deflation segment with
    the monitor's condition flags applied.
    """
    dt_s = 1.0 / config.fs_hz
    n_samples = int(np.ceil((config.max_cycle_time_s + 8.0) / dt_s)) + 1
    time_s = np.arange(n_samples) * dt_s
    pressure = np.zeros(n_samples)
    phase = np.zeros(n_samples, dtype=np.int8)
    plant = cuff.CuffPlant(faults)
    events: list[tuple[float, str, str]] = []
    servo = _Servo(config)
    low_rate_since: float | None = None
    fast_rate_streak = 0
    last_rate_update = 0
    motion_mmhg = cuff.motion_waveform_mmhg(time_s, faults, rng)

    state = PHASE_INFLATE
    events.append((0.0, "INFLATE_START", f"target {config.inflation_target_mmhg:g} mmHg"))
    i = 0
    while i < n_samples:
        t = time_s[i]
        phase[i] = state
        sampled = _sensor_sample(plant.pressure_mmhg + motion_mmhg[i], rng)

        # --- safety stops, every sample, on the sampled pressure ---
        if sampled >= config.overpressure_limit_mmhg:
            events.append((t, "ABORT_OVERPRESSURE", f"cuff at {sampled:.1f} mmHg"))
            # hardware emergency chain: kill the pump power relay, open the exhaust solenoid
            plant.pump_disabled = True
            state = PHASE_EXHAUST
        elif t > config.max_cycle_time_s and state != PHASE_EXHAUST:
            events.append((t, "ABORT_TIMEOUT", f"cycle exceeded {config.max_cycle_time_s:g} s"))
            state = PHASE_EXHAUST

        # --- heartbeat pushes blood into the cuff: quasi-static volume pulse ---
        beat_k, beat_u = schedule.phase_at(t)
        dv_ml = 0.0
        if beat_k >= 0:
            u1 = min(beat_u + dt_s / schedule.rr_s[beat_k], 1.0)
            amp_ml = (subject.pulse_volume_ml * faults.weak_pulse_factor
                      * schedule.volume_ml[beat_k]
                      * physiology.beat_volume_norm(plant.pressure_mmhg,
                                                    schedule.sbp_mmhg[beat_k],
                                                    schedule.dbp_mmhg[beat_k], subject))
            dv_ml = amp_ml * (float(physiology.pulse_shape(u1)) - float(physiology.pulse_shape(beat_u)))

        # --- state machine ---
        if state == PHASE_INFLATE:
            plant.step(dt_s, True, 0.0, dv_ml)
            if sampled >= config.inflation_target_mmhg:
                plant.inflate_end_s = t
                state = PHASE_HOLD
                events.append((t, "INFLATE_END", f"{plant.pressure_mmhg:.1f} mmHg"))
            elif t > config.inflation_timeout_s:
                events.append((t, "ABORT_LEAK_INFLATE", "target not reached within the inflation timeout"))
                state = PHASE_EXHAUST
        elif state == PHASE_HOLD:
            plant.step(dt_s, False, 0.0, dv_ml)
            if t >= plant.inflate_end_s + config.hold_s:
                state = PHASE_DEFLATE
                low_rate_since = None
                events.append((t, "DEFLATE_START", f"commanded {config.deflation_rate_mmhg_s:g} mmHg/s"))
        elif state == PHASE_DEFLATE:
            servo.observe(t, plant.pressure_mmhg)
            plant.step(dt_s, False, servo.conductance(plant.pressure_mmhg), dv_ml)
            if (t >= _deflate_start_s(events) + config.rate_check_delay_s
                    and servo.updates != last_rate_update):   # once per fresh rate reading
                last_rate_update = servo.updates
                if servo.rate_mmhg_s > config.rate_max_mmhg_s:
                    fast_rate_streak += 1
                    if fast_rate_streak >= 2:   # two consecutive windows, not one oscillation
                        events.append((t, "ABORT_LEAK", f"deflation {servo.rate_mmhg_s:.1f} mmHg/s above "
                                                        f"{config.rate_max_mmhg_s:g} mmHg/s limit"))
                        state = PHASE_EXHAUST
                elif servo.rate_mmhg_s < config.rate_min_mmhg_s:
                    fast_rate_streak = 0
                    if low_rate_since is None:
                        low_rate_since = t
                    elif t - low_rate_since > config.kink_confirm_s:
                        events.append((t, "ABORT_KINK", f"deflation {servo.rate_mmhg_s:.2f} mmHg/s below "
                                                        f"{config.rate_min_mmhg_s:g} mmHg/s for "
                                                        f"{config.kink_confirm_s:g} s"))
                        state = PHASE_EXHAUST
                else:
                    fast_rate_streak = 0
                    low_rate_since = None
            if state == PHASE_DEFLATE and sampled <= config.bleed_stop_mmhg:
                events.append((t, "DEFLATE_END", f"{sampled:.1f} mmHg"))
                state = PHASE_EXHAUST
        elif state == PHASE_EXHAUST:
            # the fast-exhaust solenoid acts directly on the valve seat, independent of the
            # servo valve path, so it works even with a dead valve driver
            plant.emergency_exhaust = True
            if plant.pressure_mmhg <= 1.0:
                events.append((t, "EXHAUST_END", "cuff empty"))
                break
            plant.step(dt_s, False, 0.0)

        pressure[i] = sampled
        i += 1

    used = i
    trace = Trace(time_s[:used], pressure[:used], phase[:used], config.fs_hz, events,
                  plant.max_pressure_mmhg)
    envelope = analyze.filters.oscillation_envelope_mmhg(trace.pressure_mmhg, config.fs_hz)
    ac = analyze.filters.ac_signal_mmhg(trace.pressure_mmhg, config.fs_hz)
    excluded = analyze.filters.motion_mask(ac, config.fs_hz)
    result = analyze.measure_deflation(envelope, trace.pressure_mmhg, config.fs_hz,
                                       trace.mask(PHASE_DEFLATE), config.ratios)
    result.duration_s = float(trace.time_s[-1])
    result.max_pressure_mmhg = float(plant.max_pressure_mmhg)

    # --- cycle-level condition flags from the event log ---
    codes = {code for _, code, _ in events}
    abort_codes = {"ABORT_OVERPRESSURE", "ABORT_LEAK", "ABORT_LEAK_INFLATE", "ABORT_KINK", "ABORT_TIMEOUT"}
    if "ABORT_OVERPRESSURE" in codes:
        result.status |= Status.OVERPRESSURE
    if "ABORT_LEAK" in codes or "ABORT_LEAK_INFLATE" in codes:
        result.status |= Status.LEAK
    if "ABORT_KINK" in codes:
        result.status |= Status.KINKED_HOSE
    if "ABORT_TIMEOUT" in codes:
        result.status |= Status.TIMEOUT
    if codes & abort_codes:
        result.sbp_mmhg = result.map_mmhg = result.dbp_mmhg = float("nan")
        # the cycle never produced measurement data: signal-level flags from the truncated
        # deflation would only describe the abort, not a condition of the measurement
        result.status &= ~(Status.WEAK_PULSE | Status.ARRHYTHMIA | Status.MOTION
                           | Status.NO_FINDING | Status.HYPOTENSION)
    elif analyze.occlusion_insufficient(envelope, trace.pressure_mmhg, config.fs_hz,
                                        trace.mask(PHASE_DEFLATE), excluded):
        result.status |= Status.INSUFFICIENT_OCCLUSION
    return trace, envelope, result, events


class NibpMonitor:
    """The complete measurement: one cycle, plus a re-inflated cycle when the first failed
    to occlude the artery. All simulated: no hardware anywhere."""

    def __init__(self, config: MonitorConfig | None = None):
        self.config = config or MonitorConfig()

    def run(self, subject: physiology.Subject, seed: int,
            faults: cuff.Faults | None = None) -> NibpResult:
        """Run a full measurement on a synthetic subject; returns the merged result."""
        faults = faults or cuff.Faults()
        physiology.validate_subject(subject)
        config = self.config
        rng = np.random.default_rng(seed)
        horizon = config.max_cycle_time_s * 2 + 20.0
        schedule = physiology.build_beat_schedule(subject, horizon, np.random.default_rng(seed + 1))

        trace, envelope, result, events = run_cycle(subject, config, rng, faults, schedule)
        traces = [trace]
        all_events = list(events)
        if (result.status & Status.INSUFFICIENT_OCCLUSION) and config.allow_reinflate \
                and config.inflation_target_mmhg + config.reinflate_extra_mmhg <= config.max_target_mmhg:
            target2 = min(config.inflation_target_mmhg + config.reinflate_extra_mmhg,
                          config.max_target_mmhg)
            all_events.append((trace.time_s[-1], "REINFLATE",
                               f"occlusion failed, re-inflating to {target2:g} mmHg"))
            config2 = MonitorConfig(**{**config.__dict__, "inflation_target_mmhg": target2})
            trace2, _, result2, events2 = run_cycle(subject, config2, rng, faults, schedule)
            traces.append(trace2)
            all_events.extend(events2)
            merged_status = result2.status | Status.REINFLATED
            merged_sbp, merged_map, merged_dbp = result2.sbp_mmhg, result2.map_mmhg, result2.dbp_mmhg
            if result2.status & Status.INSUFFICIENT_OCCLUSION:
                # even the higher second inflation never occluded the artery: the envelope
                # cannot support a reading, so none is shown (the flag stays set)
                merged_sbp = merged_map = merged_dbp = float("nan")
            merged = NibpResult(
                sbp_mmhg=merged_sbp, map_mmhg=merged_map, dbp_mmhg=merged_dbp,
                status=merged_status,
                moa_mmhg=result2.moa_mmhg, peak_pressure_mmhg=result2.peak_pressure_mmhg,
                excluded_fraction=result2.excluded_fraction, n_beats=result2.n_beats,
                deflation_rate_mmhg_s=result2.deflation_rate_mmhg_s,
                bin_pressure_mmhg=result2.bin_pressure_mmhg,
                bin_envelope_mmhg=result2.bin_envelope_mmhg,
                beat_intervals_s=result2.beat_intervals_s,
                duration_s=result.duration_s + result2.duration_s,
                max_pressure_mmhg=max(result.max_pressure_mmhg, result2.max_pressure_mmhg),
                n_inflations=2)
            merged.traces = traces
            merged.events = all_events
            return merged
        result.traces = traces
        result.events = all_events
        return result
