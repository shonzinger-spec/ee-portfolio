"""Detection delay and false alarms over many simulated batteries. Takes about a minute.

Run from the project folder: PYTHONPATH=. python3 scripts/seed_study.py
"""
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from battery_isc.model import SimulationConfig, generate_synthetic, run_pipeline


def run(job):
    seed, resistance, fault_hour = job
    cfg = SimulationConfig(seed=seed, fault_resistance_ohm=resistance, fault_hour=fault_hour)
    steps = run_pipeline(generate_synthetic(cfg), cfg)["alert_step"]
    faulted = np.arange(cfg.cells) == cfg.fault_cell
    if fault_hour > cfg.duration_hours:
        faulted[:] = False
    delay = steps[cfg.fault_cell] * cfg.dt_s / 3600 - fault_hour if steps[cfg.fault_cell] >= 0 else np.inf
    return delay, int(np.count_nonzero(steps[~faulted] >= 0))


def main():
    print("36 h record, short starts at 18 h unless noted")
    print(f"{'case':<26}{'batteries':>10}{'found':>7}{'delay h (min - max)':>22}{'false alarms':>14}")
    cases = [(f"{ohm} ohm", 24 if ohm == 80 else 8, ohm, 18.0) for ohm in (20, 80, 320, 640, 1000, 1900)]
    cases += [("80 ohm from 2 h", 8, 80, 2.0), ("no short", 24, 80, 999.0)]
    with ProcessPoolExecutor() as pool:
        for name, count, ohm, hour in cases:
            delays, false_alarms = zip(*pool.map(run, [(seed, ohm, hour) for seed in range(count)]))
            found = [d for d in delays if np.isfinite(d)]
            spread = f"{min(found):.1f} - {max(found):.1f}" if found else "-"
            print(f"{name:<26}{count:>10}{len(found):>7}{spread:>22}{sum(false_alarms):>14}")


if __name__ == "__main__":
    main()
