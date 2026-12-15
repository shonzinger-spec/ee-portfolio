from sdr_fsk import Config,make_frame,transmit,receive


def main():
    payload=b"FSK demo"
    cfg=Config()
    result=receive(transmit(make_frame(payload),cfg,carrier_offset_hz=850,
                            timing_offset_samples=13,snr_db=20,seed=77),cfg)
    print(f"status={result['status']} payload={result.get('payload',b'').decode(errors='replace')} "
          f"estimated_cfo_hz={result['cfo_hz']:.1f} timing_samples={result['timing_offset_samples']}")
    return int(result["status"]!="ok" or result["payload"]!=payload)


if __name__=="__main__":raise SystemExit(main())
