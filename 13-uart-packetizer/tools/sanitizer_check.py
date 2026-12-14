#!/usr/bin/env python3
"""Compile the C parser with ASan/UBSan and fuzz it with deterministic bytes."""

from __future__ import annotations

import random
import subprocess
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
FUZZ_BYTES = 1_000_000


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="uart-sanitizer-") as temporary:
        binary = Path(temporary) / "uart_cli"
        compile_result = subprocess.run(
            [
                "cc",
                "-std=c99",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-pedantic",
                "-O1",
                "-g",
                "-fsanitize=address,undefined",
                "-fno-omit-frame-pointer",
                str(PROJECT_ROOT / "uart_packet" / "protocol.c"),
                str(PROJECT_ROOT / "uart_packet" / "uart_cli.c"),
                "-o",
                str(binary),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if compile_result.returncode != 0:
            print("FATAL sanitizer compilation failed")
            print(compile_result.stderr)
            return 1

        fuzz_data = random.Random(3307).randbytes(FUZZ_BYTES)
        run_result = subprocess.run(
            [str(binary), "parse", "257"],
            input=fuzz_data,
            capture_output=True,
            check=False,
        )
        if run_result.returncode != 0:
            print("FATAL sanitizer run failed")
            print(run_result.stderr.decode("utf-8", errors="replace"))
            return 1

        output = run_result.stdout.decode("ascii")
        stats_line = next(
            (line for line in output.splitlines() if line.startswith("STATS ")), ""
        )
        print("UART Packetizer & CRC-32 - ASan/UBSan fuzz check")
        print(f"METRIC fuzz_input_bytes {FUZZ_BYTES}")
        print(stats_line)
        passed = "packets_emitted=0" in stats_line and "max_buffer_used=520" in stats_line
        print("PASS" if passed else "FAIL")
        return int(not passed)


if __name__ == "__main__":
    raise SystemExit(main())
