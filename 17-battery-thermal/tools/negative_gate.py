"""Break one term of the cell model at a time and require the tests to fail."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
MUTANTS = {
    "discharge_raises_soc": ("dsoc = -amps", "dsoc = amps"),
    "no_ohmic_heat": ("amps**2 * config.resistance_ohm + ", ""),
    "no_polarization_heat": (" + v_rc**2 / config.r_polarization_ohm\n", "\n"),
    "no_reaction_heat": ("+ reaction_rate * config.reaction_heat_j", ""),
    "no_cooling": ("- (temp_c - config.ambient_c)", "- 0 * (temp_c - config.ambient_c)"),
    "wrong_kelvin_offset": ("temp_c + 273.15, 1.0", "temp_c + 263.15, 1.0"),
    "polarization_sign": ("config.resistance_ohm + polarization", "config.resistance_ohm - polarization"),
    "slow_polarization": ("config.r_polarization_ohm * config.c_polarization_f)", "2 * config.r_polarization_ohm * config.c_polarization_f)"),
    "no_temperature_stop": ("events = (thermal_limit_event, ", "events = ("),
    "no_empty_stop": ("events = (thermal_limit_event, empty_event, ", "events = (thermal_limit_event, "),
}


def run_tests(root):
    return subprocess.run([sys.executable, "-B", "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider"],
                          cwd=root, capture_output=True, text=True)


def main():
    source = (ROOT / "battery_model/cell.py").read_text()
    failures = 0
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("battery_model", "tests"):
            shutil.copytree(ROOT / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
        target = Path(tmp) / "battery_model/cell.py"
        baseline = run_tests(tmp).returncode
        print(f"BASELINE {'PASS' if baseline == 0 else 'FAIL'}")
        failures += baseline != 0
        for name, (old, new) in MUTANTS.items():
            assert source.count(old) == 1, name
            target.write_text(source.replace(old, new))
            result = run_tests(tmp)
            # Exit code 1 means a test failed; anything else is a broken run, not a detection.
            caught = result.returncode == 1 and "FAILED" in result.stdout
            print(f"MUTANT {name} {'CAUGHT' if caught else 'SURVIVED'}")
            failures += not caught
    print("PASS" if not failures else "FAIL")
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
