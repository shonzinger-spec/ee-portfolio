"""Held-out SNR/CFO/timing recovery study using synthetic complex baseband."""
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from pathlib import Path
from sdr_fsk import Config,make_frame,transmit,receive


def main():
    cfg=Config();payload=b"held-out payload";bits=make_frame(payload)
    snrs=(5,10,15,20,25);success=[];errors=[]
    for snr in snrs:
        good=0;err=[]
        for seed in range(300,320):
            cfo=(-1)**seed*(350+(seed%5)*180);timing=seed%cfg.samples_per_symbol
            received=transmit(bits,cfg,carrier_offset_hz=cfo,timing_offset_samples=timing,
                              snr_db=snr,seed=seed)
            output=receive(received,cfg)
            good+=output["status"]=="ok" and output.get("payload")==payload
            err.append(abs(output["cfo_hz"]-cfo))
        success.append(good/20);errors.append(float(np.median(err)))
        print(f"SNR={snr}dB packets_ok={good}/20 median_cfo_error_hz={errors[-1]:.1f}")
    ramp_payload=bytes(range(48));ramp_bits=make_frame(ramp_payload);drift=2.0;initial_cfo=600.0
    ramp=receive(transmit(ramp_bits,cfg,carrier_offset_hz=initial_cfo,
                          carrier_drift_hz_per_symbol=drift,timing_offset_samples=23,
                          snr_db=30,seed=88),cfg)
    expected_end=initial_cfo+drift*(len(ramp_bits)-1)
    ramp_error=abs(ramp.get("cfo_hz",float("inf"))-expected_end)
    ramp_ok=ramp.get("status")=="ok" and ramp.get("payload")==ramp_payload
    print(f"CARRIER_RAMP packet_ok={int(ramp_ok)} end_cfo_error_hz={ramp_error:.1f}")
    print(f"METRIC overall_packet_success {np.mean(success):.4f}")
    print(f"METRIC median_cfo_error_hz {np.median(errors):.1f}")
    fig,ax=plt.subplots();ax.plot(snrs,success,marker="o");ax.set(xlabel="SNR (dB)",ylabel="Packet success fraction",ylim=(0,1.05),title="Synthetic 2-FSK receiver")
    fig.tight_layout();out=Path(__file__).parent/"docs";out.mkdir(exist_ok=True);fig.savefig(out/"snr_sweep.png",dpi=140);plt.close(fig)
    return int(np.mean(success)<.85 or not ramp_ok or ramp_error>20)


if __name__=="__main__":raise SystemExit(main())
