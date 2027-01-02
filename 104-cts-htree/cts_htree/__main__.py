import argparse
import json
from pathlib import Path

from .model import Buffer, Design, Sink, optimize


def main() -> None:
    parser = argparse.ArgumentParser(description="Educational RC H-tree clock distribution optimizer")
    parser.add_argument("--input", type=Path, default=Path(__file__).resolve().parent.parent / "examples" / "die.json")
    parser.add_argument("--output", type=Path, default=Path("output/cts-result.json"))
    args = parser.parse_args()
    try:
        raw = json.loads(args.input.read_text())
        buffers = tuple(Buffer(**item) for item in raw["buffers"])
        design = Design(raw["width_um"], raw["height_um"], tuple(Sink(**item) for item in raw["sinks"]),
                        raw["wire_resistance_ohm_per_um"], raw["wire_capacitance_ff_per_um"],
                        raw["driver_resistance_ohm"], buffers)
        target, depth = raw.get("skew_target_ps", 1.0), raw.get("max_buffer_depth", 3)
        result = optimize(design, target, depth)
        result["simple_tree"] = optimize(design, target, depth, balanced=False)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(f"cannot use {args.input}: {error}")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    if not result["target_met"]:
        print("WARNING: the skew target is missed")
    elif not result["target_met_on_19_of_20_chips"]:
        print("WARNING: the skew target is met on paper, but not once wires and buffers vary from chip to chip")


if __name__ == "__main__":
    main()
