"""SNR/CFO/timing recovery study using synthetic complex baseband."""
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from pathlib import Path
from sdr_fsk import Config,make_frame,transmit,receive

SNRS=(-10,-8,-6,-4,-2,0,5,10,20)
OFFSETS=(800,20_000,40_000)


def main():
    cfg=Config();payload=b"held-out payload";bits=make_frame(payload);trials=cfg.samples_per_symbol
    # SNR is per sample over the full 96 kHz band. Eb/N0 is higher by 10 log10(samples per bit).
    gain=10*np.log10(cfg.samples_per_symbol)
    print(f"{trials} packets per point, one for each sample phase; seeds 300..{299+trials}; Eb/N0 = SNR + {gain:.1f} dB")
    success=np.zeros((len(OFFSETS),len(SNRS)));wrong=0;errors={}
    for a,offset in enumerate(OFFSETS):
        for b,snr in enumerate(SNRS):
            err=[]
            for k in range(trials):
                cfo=(-1)**k*offset
                output=receive(transmit(bits,cfg,carrier_offset_hz=cfo,timing_offset_samples=k,
                                        snr_db=snr,seed=300+k),cfg)
                good=output["status"]=="ok" and output["payload"]==payload
                wrong+=output["status"]=="ok" and not good
                success[a,b]+=good
                if good: err.append(abs(output["cfo_hz"]-cfo))
            errors[a,b]=float(np.median(err)) if err else float("nan")
            print(f"CFO=+/-{offset}Hz SNR={snr}dB packets_ok={int(success[a,b])}/{trials} median_cfo_error_hz={errors[a,b]:.1f}")
    success/=trials
    ramp_payload=bytes(range(48));ramp_bits=make_frame(ramp_payload);drift=2.0;initial_cfo=600.0
    ramp=receive(transmit(ramp_bits,cfg,carrier_offset_hz=initial_cfo,
                          carrier_drift_hz_per_symbol=drift,timing_offset_samples=23,
                          snr_db=30,seed=88),cfg)
    ramp_error=abs(ramp.get("cfo_hz",float("inf"))-(initial_cfo+drift*(len(ramp_bits)-1)))
    ramp_ok=ramp.get("status")=="ok" and ramp.get("payload")==ramp_payload
    print(f"CARRIER_RAMP packet_ok={int(ramp_ok)} end_cfo_error_hz={ramp_error:.1f}")
    high=success[:,np.array(SNRS)>=5]
    print(f"METRIC packet_success_at_5dB_and_above {high.mean():.4f}")
    print(f"METRIC wrong_payload_accepted {wrong}")
    fig,ax=plt.subplots()
    for offset,row,style in zip(OFFSETS,success,("o-","s--","^:")):
        ax.plot(SNRS,row,style,label=f"offset \u00b1{offset/1000:g} kHz")
    ax.set(xlabel="SNR per sample (dB)",ylabel="Packet success fraction",ylim=(-.02,1.05),title="Synthetic 2-FSK receiver")
    ax.grid(alpha=.3);ax.legend()
    fig.tight_layout();out=Path(__file__).parent/"docs";out.mkdir(exist_ok=True);fig.savefig(out/"snr_sweep.png",dpi=140);plt.close(fig)
    return int(high.min()<1 or not ramp_ok or ramp_error>20)


if __name__=="__main__":raise SystemExit(main())
