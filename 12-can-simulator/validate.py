"""Deterministic arbitration and offered-load validation."""
from can_sim import Ecu,simulate_bus


def main():
    ecus=[Ecu("ecu_a",0x080,10,lambda t:b"\x01"),
          Ecu("ecu_b",0x120,10,lambda t:b"\x02"),
          Ecu("ecu_c",0x220,20,lambda t:b"\x03")]
    result=simulate_bus(ecus,200)
    winners=[row["source"] for row in result]
    arbitration_losses=sum(len(row["arbitration_losers"]) for row in result)
    ordered=all(a["start_ms"]<=b["start_ms"] for a,b in zip(result,result[1:]))
    ids={ecu.name:ecu.identifier for ecu in ecus}
    lowest_id_first=all(row["identifier"]<ids[name] for row in result for name in row["arbitration_losers"])
    delivered=len(result)==20+20+10
    gaps=[b["start_ms"]-a["end_ms"] for a,b in zip(result,result[1:])]
    spaced=min(gaps)>=3/500-1e-9          # three-bit intermission at 500 kbit/s
    load=sum(row["end_ms"]-row["start_ms"] for row in result)/200
    print("CAN event simulation validation (software model; not conformance certification)")
    print("Configuration: 500 kbit/s, 3 periodic ECUs, duration=200 ms")
    print(f"METRIC frames {len(result)}")
    print(f"METRIC arbitration_losses {arbitration_losses}")
    print(f"METRIC chronology_valid {int(ordered)}")
    print(f"METRIC lower_id_wins_contention {int(lowest_id_first)}")
    print(f"METRIC all_released_frames_sent {int(delivered)}")
    print(f"METRIC intermission_respected {int(spaced)}")
    print(f"METRIC bus_load {load:.4f}")
    passed=ordered and lowest_id_first and delivered and spaced and arbitration_losses>0
    print("PASS" if passed else "FAIL")
    return int(not passed)


if __name__=="__main__":raise SystemExit(main())
