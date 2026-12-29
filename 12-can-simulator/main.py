"""Example competing periodic ECUs and human-readable signal decoding."""
from can_sim import Ecu,simulate_bus


def payload(speed_rpm, temperature_c):
    return int(speed_rpm).to_bytes(2,"big")+int(round(temperature_c*10)).to_bytes(2,"big")


def main():
    ecus=[Ecu("engine",0x120,10,lambda t:payload(1800+t%300,92.0)),
          Ecu("brakes",0x080,20,lambda t:payload(0,35.0)),
          Ecu("battery",0x220,50,lambda t:payload(2400,28.0))]
    log=simulate_bus(ecus,100)
    print("start_ms source   id payload_hex decoded")
    for row in log:
        data=bytes.fromhex(row["payload_hex"])
        decoded=f"speed={int.from_bytes(data[:2],'big')} rpm, temperature={int.from_bytes(data[2:4],'big')/10:.1f} C"
        print(f"{row['start_ms']:>8.3f} {row['source']:<8} 0x{row['identifier']:03X} {row['payload_hex']} {decoded} {row['status']}")
    print(f"transmitted_frames={len(log)} arbitration_losses={sum(len(x['arbitration_losers']) for x in log)}")


if __name__=="__main__":main()
