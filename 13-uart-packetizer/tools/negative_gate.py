#!/usr/bin/env python3
"""Negative gate: each protocol safeguard must be load-bearing.

Each mutant changes exactly one safeguard in an isolated copy of the C
source. A mutant is caught only when main.py reports at least one named
validation check as FAIL. A compiler error or harness crash does not count.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROTOCOL_SOURCE = PROJECT_ROOT / "uart_packet" / "protocol.c"


@dataclass(frozen=True)
class Mutant:
    mutant_id: str
    description: str
    old: str
    new: str


MUTANTS = [
    Mutant(
        "M1",
        "CRC table entry changed",
        "0x77073096u, 0xEE0E612Cu",
        "0x77073097u, 0xEE0E612Cu",
    ),
    Mutant(
        "M2",
        "CRC final XOR removed",
        "return state ^ 0xFFFFFFFFu;",
        "return state;",
    ),
    Mutant(
        "M3",
        "exact decoded-length check removed",
        "if (decoded_length != expected_length) {",
        (
            "if (decoded_length != expected_length &&\n"
            "        expected_length == sizeof(parser->decoded_body) + 1u) {"
        ),
    ),
    Mutant(
        "M4",
        "oversize error counter removed",
        "parser->oversize_errors++;",
        "(void)0;",
    ),
    Mutant(
        "M5",
        "non-canonical escape continuation check removed",
        (
            "            const bool canonical_continuation =\n"
            "                decoded_byte == UART_ESC || decoded_byte == UART_SOF ||\n"
            "                decoded_byte == UART_EOF;"
        ),
        "            const bool canonical_continuation = true;",
    ),
    Mutant(
        "M6",
        "unexpected-SOF resynchronisation removed",
        (
            "        if (byte == UART_SOF) {\n"
            "            parser->framing_errors++;\n"
            "            parser_start_frame(parser);\n"
            "            continue;\n"
            "        }"
        ),
        (
            "        if (false) {\n"
            "            parser->framing_errors++;\n"
            "            parser_start_frame(parser);\n"
            "            continue;\n"
            "        }"
        ),
    ),
    Mutant(
        "M7",
        "received-CRC comparison inverted",
        (
            "if (uart_crc32(parser->decoded_body, decoded_length - 4u) "
            "!= received_crc) {"
        ),
        (
            "if (uart_crc32(parser->decoded_body, decoded_length - 4u) "
            "== received_crc) {"
        ),
    ),
    Mutant(
        "M8",
        "wire-byte escaping disabled",
        (
            "    return body_byte == UART_SOF || body_byte == UART_EOF ||\n"
            "           body_byte == UART_ESC;"
        ),
        (
            "    return body_byte == UART_SOF && body_byte == UART_EOF &&\n"
            "           body_byte == UART_ESC;"
        ),
    ),
    Mutant(
        "M9",
        "sequence decoded as big endian",
        (
            "        packet.sequence = (uint16_t)parser->decoded_body[0] |\n"
            "                          ((uint16_t)parser->decoded_body[1] << 8u);"
        ),
        (
            "        packet.sequence = ((uint16_t)parser->decoded_body[0] << 8u) |\n"
            "                          (uint16_t)parser->decoded_body[1];"
        ),
    ),
    Mutant(
        "M10",
        "receiver escape XOR removed",
        "(uint8_t)(byte ^ UART_ESC_XOR)",
        "(uint8_t)byte",
    ),
]


def replace_once(source: str, old: str, new: str) -> str:
    count = source.count(old)
    if count != 1:
        raise RuntimeError(f"mutation target occurs {count} times, expected once")
    return source.replace(old, new, 1)


def failing_checks(output: str) -> list[str]:
    failures: list[str] = []
    for line in output.splitlines():
        match = re.match(r"\s+([A-Z]\d{2})\s+.*\sFAIL$", line)
        if match is not None:
            failures.append(match.group(1))
    return failures


def run_validation(source_dir: Path) -> subprocess.CompletedProcess[str]:
    command = [
        sys.executable,
        str(PROJECT_ROOT / "main.py"),
        "--source-dir",
        str(source_dir),
    ]
    return subprocess.run(
        command,
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def copy_sources(destination: Path) -> None:
    uart_destination = destination / "uart_packet"
    uart_destination.mkdir(parents=True)
    for filename in ("protocol.h", "protocol.c", "uart_cli.c"):
        shutil.copy2(PROJECT_ROOT / "uart_packet" / filename, uart_destination / filename)


def run_mutant(mutant: Mutant) -> tuple[bool, bool, list[str], str]:
    """Return caught, crashed, failed check IDs, and diagnostic text."""
    with tempfile.TemporaryDirectory(prefix=f"uart-mutant-{mutant.mutant_id}-") as temp:
        source_dir = Path(temp)
        copy_sources(source_dir)
        protocol_path = source_dir / "uart_packet" / "protocol.c"
        source = protocol_path.read_text(encoding="utf-8")
        try:
            protocol_path.write_text(
                replace_once(source, mutant.old, mutant.new), encoding="utf-8"
            )
        except RuntimeError as error:
            return False, True, [], str(error)

        result = run_validation(source_dir)
        failed = failing_checks(result.stdout)
        if result.returncode == 0:
            return False, False, failed, "mutant passed all checks"
        if failed:
            return True, False, failed, ""
        diagnostic = result.stderr.strip() or result.stdout.strip()
        return False, True, failed, diagnostic[-240:]


def main_gate() -> int:
    print("UART Packetizer & CRC-32 - negative gate (one broken safeguard each)")
    baseline = run_validation(PROJECT_ROOT)
    if baseline.returncode != 0:
        print("baseline: FAIL")
        print(baseline.stdout)
        print(baseline.stderr)
        return 1
    print("baseline: all checks pass")

    caught_count = 0
    for mutant in MUTANTS:
        caught, crashed, failed, diagnostic = run_mutant(mutant)
        if caught:
            caught_count += 1
            verdict = "caught"
        elif crashed:
            verdict = "CRASHED"
        else:
            verdict = "NOT CAUGHT"
        failed_text = ", ".join(failed) if failed else "-"
        print(
            f"  {mutant.mutant_id:<4s} {mutant.description:<48s} "
            f"{verdict:<11s} failing: {failed_text}"
        )
        if diagnostic:
            print(f"       diagnostic: {diagnostic}")

    print(f"\n{caught_count}/{len(MUTANTS)} mutants caught")
    return 0 if caught_count == len(MUTANTS) else 1


if __name__ == "__main__":
    raise SystemExit(main_gate())
