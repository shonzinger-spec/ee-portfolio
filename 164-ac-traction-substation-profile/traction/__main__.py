from __future__ import annotations

import argparse
import json
from pathlib import Path

from .io import write_outputs
from .model import Config, PowerSegment, Train, run


def main() -> None:
    parser = argparse.ArgumentParser(description="Quasi-static 25 kV railway traction voltage and VUF profile.")
    parser.add_argument("--config", type=Path, default=Path("examples/demo.json"))
    parser.add_argument("--out", type=Path, default=Path("output/demo"))
    args = parser.parse_args()
    raw = json.loads(args.config.read_text())
    for key in ("grid_source_impedance_ohm", "transformer_impedance_ohm_secondary", "catenary_loop_impedance_ohm_per_km"):
        raw[key] = complex(*raw[key])
    raw["substation_positions_km"] = tuple(raw["substation_positions_km"])
    raw["substation_phase_pairs"] = tuple(raw["substation_phase_pairs"])
    raw["trains"] = tuple(Train(t["name"], t["initial_position_km"], t["speed_m_s"], t["start_s"],
                                tuple(PowerSegment(**seg) for seg in t["power_segments"])) for t in raw["trains"])
    config = Config(**raw)
    result = run(config)
    print(json.dumps(write_outputs(config, result, args.out), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
