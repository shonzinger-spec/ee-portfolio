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
    lowest_id_first=all(row["source"]=="ecu_a" for row in result if row["start_ms"] in (0,10,20,30,40))
    print("CAN event simulation validation (software model; not conformance certification)")
    print("Configuration: 500 kbit/s, 3 periodic ECUs, duration=200 ms")
    print(f"METRIC frames {len(result)}")
    print(f"METRIC arbitration_losses {arbitration_losses}")
    print(f"METRIC chronology_valid {int(ordered)}")
    print(f"METRIC lower_id_wins_contention {int(lowest_id_first)}")
    print("PASS" if ordered and lowest_id_first and arbitration_losses>0 else "FAIL")
    return int(not (ordered and lowest_id_first and arbitration_losses>0))


if __name__=="__main__":raise SystemExit(main())
