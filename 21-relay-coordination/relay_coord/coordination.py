"""Radial main/backup inverse-time overcurrent relay coordination model."""
from dataclasses import dataclass
from enum import Enum
from itertools import product

import numpy as np


class CurveFamily(Enum):
    IEEE_MODERATELY_INVERSE = (0.0515, 0.1140, 0.02)
    IEEE_VERY_INVERSE = (19.61, 0.4910, 2.0)
    IEEE_EXTREMELY_INVERSE = (28.2, 0.1217, 2.0)


@dataclass(frozen=True)
class Relay:
    name: str
    ct_primary_a: float
    ct_secondary_a: float = 5.0
    load_current_primary_a: float = 400.0
    pickup_candidates_secondary_a: tuple = (6.0, 6.5, 7.0, 7.5)
    tds_candidates: tuple = tuple(round(value, 2) for value in np.arange(0.50, 2.01, 0.01))
    curve: CurveFamily = CurveFamily.IEEE_VERY_INVERSE
    pickup_margin_factor: float = 1.25

    def __post_init__(self):
        if min(self.ct_primary_a, self.ct_secondary_a, self.load_current_primary_a,
               self.pickup_margin_factor) <= 0:
            raise ValueError("relay ratings and pickup margin must be positive")
        if not self.pickup_candidates_secondary_a or not self.tds_candidates:
            raise ValueError("relay setting candidates cannot be empty")
        if any(value <= 0 for value in self.pickup_candidates_secondary_a):
            raise ValueError("pickup candidates must be positive")
        if any(value <= 0 for value in self.tds_candidates):
            raise ValueError("TDS candidates must be positive")

    @property
    def minimum_load_safe_pickup_secondary_a(self):
        return (self.load_current_primary_a / self.ct_primary_a
                * self.ct_secondary_a * self.pickup_margin_factor)


@dataclass(frozen=True)
class FaultCase:
    name: str
    symmetrical_current_primary_a: float

    def __post_init__(self):
        if self.symmetrical_current_primary_a <= 0:
            raise ValueError("symmetrical fault current must be positive")


@dataclass(frozen=True)
class RelaySettings:
    pickup_secondary_a: float
    tds: float

    def __post_init__(self):
        if self.pickup_secondary_a <= 0 or self.tds <= 0:
            raise ValueError("pickup and TDS must be positive")


def pickup_multiple(fault_current_primary_a, relay, settings):
    measured_secondary = fault_current_primary_a * relay.ct_secondary_a / relay.ct_primary_a
    return measured_secondary / settings.pickup_secondary_a


def operate_time_s(fault_current_primary_a, relay, settings):
    """Static inverse-time curve: t = TDS*(A/(PSM**p - 1) + B)."""
    multiple = pickup_multiple(fault_current_primary_a, relay, settings)
    if multiple <= 1.0:
        return float("inf")
    coefficient_a, coefficient_b, exponent = relay.curve.value
    return settings.tds * (coefficient_a / (multiple ** exponent - 1.0) + coefficient_b)


def coordination_matrix(faults, primary, backup, primary_settings,
                        backup_settings, minimum_margin_s=0.30):
    rows = []
    for fault in faults:
        primary_multiple = pickup_multiple(
            fault.symmetrical_current_primary_a, primary, primary_settings)
        backup_multiple = pickup_multiple(
            fault.symmetrical_current_primary_a, backup, backup_settings)
        primary_time = operate_time_s(
            fault.symmetrical_current_primary_a, primary, primary_settings)
        backup_time = operate_time_s(
            fault.symmetrical_current_primary_a, backup, backup_settings)
        margin = backup_time - primary_time
        rows.append({
            "fault": fault.name,
            "fault_current_primary_a": fault.symmetrical_current_primary_a,
            "primary_psm": primary_multiple,
            "backup_psm": backup_multiple,
            "primary_time_s": primary_time,
            "backup_time_s": backup_time,
            "coordination_margin_s": margin,
            "coordinated": (primary_multiple > 1.0 and backup_multiple > 1.0
                            and margin + 1e-9 >= minimum_margin_s),
        })
    return rows


def _load_safe_candidates(relay):
    return [value for value in relay.pickup_candidates_secondary_a
            if value + 1e-12 >= relay.minimum_load_safe_pickup_secondary_a]


def optimize_settings(faults, primary, backup, minimum_margin_s=0.30):
    """Exhaustively minimize primary clearing time over discrete pickup/TDS grids.

    Feasible settings must keep both relays sensitive to every supplied fault,
    keep pickup above maximum load with the configured margin, and preserve the
    requested main/backup separation at all fault-current points.
    """
    if minimum_margin_s <= 0:
        raise ValueError("coordination margin must be positive")
    if not faults:
        raise ValueError("at least one fault case is required")
    primary_pickups = _load_safe_candidates(primary)
    backup_pickups = _load_safe_candidates(backup)
    if not primary_pickups or not backup_pickups:
        raise ValueError("no load-safe pickup candidate is available")

    best = None
    best_objective = float("inf")
    for pickup_p, pickup_b in product(primary_pickups, backup_pickups):
        primary_settings_candidates = [RelaySettings(pickup_p, tds)
                                       for tds in primary.tds_candidates]
        backup_settings_candidates = [RelaySettings(pickup_b, tds)
                                      for tds in backup.tds_candidates]
        for psm_minimum in (
            min(pickup_multiple(f.symmetrical_current_primary_a, primary,
                                primary_settings_candidates[0])
                for f in faults),
            min(pickup_multiple(f.symmetrical_current_primary_a, backup,
                                backup_settings_candidates[0])
                for f in faults),
        ):
            if psm_minimum <= 1.0:
                break
        else:
            primary_times = np.array([
                [operate_time_s(f.symmetrical_current_primary_a, primary, setting)
                 for f in faults] for setting in primary_settings_candidates])
            backup_times = np.array([
                [operate_time_s(f.symmetrical_current_primary_a, backup, setting)
                 for f in faults] for setting in backup_settings_candidates])
            # For each primary TDS, choose the least backup TDS meeting margin
            # at every fault; then score the primary clearing speed first.
            for p_index, p_setting in enumerate(primary_settings_candidates):
                feasible_backup = np.flatnonzero(np.all(
                    backup_times - primary_times[p_index] >= minimum_margin_s - 1e-9,
                    axis=1))
                if feasible_backup.size == 0:
                    continue
                b_index = int(feasible_backup[0])
                p_average = float(np.mean(primary_times[p_index]))
                b_average = float(np.mean(backup_times[b_index]))
                objective = p_average + 1e-3 * b_average
                if objective < best_objective:
                    best_objective = objective
                    best = (RelaySettings(pickup_p, p_setting.tds),
                            RelaySettings(pickup_b, backup_settings_candidates[b_index].tds))
    if best is None:
        raise RuntimeError("no setting combination satisfies sensitivity and coordination constraints")
    return best
