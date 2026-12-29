import numpy as np
import pytest
from sdr_fsk import Config,make_frame,transmit,receive
from sdr_fsk.modem import PREAMBLE,SYNC


def test_clean_packet_round_trip():
    cfg=Config();payload=b"telemetry"
    rx=receive(transmit(make_frame(payload),cfg,snr_db=40),cfg)
    assert rx["status"]=="ok" and rx["payload"]==payload


@pytest.mark.parametrize("timing,cfo",[(0,-700),(7,950),(39,2000)])
def test_timing_and_carrier_offset(timing,cfo):
    cfg=Config();payload=b"edge"
    rx=receive(transmit(make_frame(payload),cfg,carrier_offset_hz=cfo,
                        timing_offset_samples=timing,snr_db=25,seed=8),cfg)
    assert rx["status"]=="ok" and rx["payload"]==payload
    assert abs(rx["cfo_hz"]-cfo)<250


def test_no_sync_fails_closed():
    cfg=Config();bad=np.zeros(8000,dtype=complex)
    assert receive(bad,cfg)["status"]=="sync_not_found"


def test_invalid_rate_rejected():
    with pytest.raises(ValueError):Config(sample_rate_hz=44100,symbol_rate_hz=1200).samples_per_symbol


@pytest.mark.parametrize("timing",range(Config().samples_per_symbol))
def test_preamble_timing_acquisition_all_sample_phases(timing):
    cfg=Config();payload=b"phase"
    rx=receive(transmit(make_frame(payload),cfg,carrier_offset_hz=-1375,
                        timing_offset_samples=timing,snr_db=28,seed=timing+20),cfg)
    assert rx["status"]=="ok" and rx["payload"]==payload
    assert rx["timing_offset_samples"]==timing
    assert abs(rx["cfo_hz"]+1375)<100
    assert np.isfinite(rx["cfo_trace_hz"]).all()


@pytest.mark.parametrize("payload",[b"",bytes(range(255))])
def test_empty_and_maximum_payload(payload):
    cfg=Config()
    rx=receive(transmit(make_frame(payload),cfg,carrier_offset_hz=925,
                        timing_offset_samples=37,snr_db=32,seed=44),cfg)
    assert rx["status"]=="ok" and rx["payload"]==payload


def test_large_carrier_offset_and_arbitrary_initial_phase():
    cfg=Config();payload=b"near Nyquist"
    rx=receive(transmit(make_frame(payload),cfg,carrier_offset_hz=44_000,
                        initial_phase_rad=2.4,timing_offset_samples=19,snr_db=34,seed=11),cfg)
    assert rx["status"]=="ok" and rx["payload"]==payload
    assert abs(rx["cfo_hz"]-44_000)<100
    with pytest.raises(ValueError):
        transmit(make_frame(payload),cfg,carrier_offset_hz=45_600)


def test_decision_directed_loop_tracks_slow_carrier_drift():
    cfg=Config();payload=bytes(range(48));drift=2.0;initial_cfo=600.0
    frame=make_frame(payload)
    rx=receive(transmit(frame,cfg,carrier_offset_hz=initial_cfo,
                        carrier_drift_hz_per_symbol=drift,timing_offset_samples=23,
                        snr_db=30,seed=88),cfg)
    expected_end=initial_cfo+drift*(len(frame)-1)
    assert rx["status"]=="ok" and rx["payload"]==payload
    assert abs(rx["cfo_hz"]-expected_end)<20


def test_truncated_frame_and_bad_checksum_are_rejected():
    cfg=Config();payload=b"checksum"
    bits=make_frame(payload)
    samples=transmit(bits,cfg,snr_db=40,seed=3)
    truncated=receive(samples[:cfg.samples_per_symbol*(len(PREAMBLE)+len(SYNC)+5)],cfg)
    assert truncated["status"]=="short_frame"

    damaged=samples.copy()
    first_payload_symbol=len(PREAMBLE)+len(SYNC)+8
    start=first_payload_symbol*cfg.samples_per_symbol
    n=np.arange(cfg.samples_per_symbol)
    damaged[start:start+cfg.samples_per_symbol] *= np.exp(
        1j*4*np.pi*cfg.deviation_hz*n/cfg.sample_rate_hz
    )
    result=receive(damaged,cfg)
    assert result["status"]=="checksum_error"


def test_malformed_vectors_and_frame_inputs_fail_closed():
    cfg=Config()
    assert receive(np.array([],dtype=complex),cfg)["status"]=="short_frame"
    assert receive(np.zeros((2,100),dtype=complex),cfg)["status"]=="invalid_iq"
    assert receive(np.full(4000,np.nan+0j),cfg)["status"]=="invalid_iq"
    assert receive(["not-iq"]*4000,cfg)["status"]=="invalid_iq"
    assert receive(np.zeros(cfg.samples_per_symbol*5,dtype=complex),cfg)["status"]=="short_frame"
    with pytest.raises(ValueError):make_frame(b"x"*256)
    with pytest.raises(ValueError):transmit([0,1,2],cfg)
    with pytest.raises(ValueError):Config(deviation_hz=48_000)


@pytest.mark.parametrize("cfo",[-40_000,-20_000,800,20_000,40_000])
def test_large_offsets_survive_noise(cfo):
    cfg=Config();payload=b"offset"
    for seed in range(5):
        rx=receive(transmit(make_frame(payload),cfg,carrier_offset_hz=cfo,
                            timing_offset_samples=16*seed,snr_db=5,seed=seed),cfg)
        assert rx["status"]=="ok" and rx["payload"]==payload
        assert abs(rx["cfo_hz"]-cfo)<250


def test_frequency_loop_is_needed_for_drift(monkeypatch):
    cfg=Config();payload=bytes(range(120));frame=make_frame(payload)
    samples=transmit(frame,cfg,carrier_drift_hz_per_symbol=6.0,snr_db=25,seed=4)
    assert receive(samples,cfg).get("payload")==payload
    monkeypatch.setattr("sdr_fsk.modem.FREQUENCY_LOOP_GAIN",0.0)
    assert receive(samples,cfg)["status"]!="ok"


def test_transmitter_phase_is_continuous():
    cfg=Config()
    phase=np.angle(np.exp(1j*np.diff(np.angle(transmit(make_frame(b"cp"),cfg,snr_db=200)[:-cfg.samples_per_symbol]))))
    assert np.allclose(np.abs(phase),2*np.pi*cfg.deviation_hz/cfg.sample_rate_hz,atol=1e-6)


def test_additive_checksum_misses_swapped_bytes():
    """Documents the limitation stated in the README."""
    cfg=Config();bits=make_frame(b"AB");start=len(PREAMBLE)+len(SYNC)+8
    bits[start:start+16]=np.r_[bits[start+8:start+16],bits[start:start+8]]
    assert receive(transmit(bits,cfg),cfg)["payload"]==b"BA"
