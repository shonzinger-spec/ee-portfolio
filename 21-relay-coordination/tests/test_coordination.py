from dataclasses import replace
from itertools import product

import pytest

from relay_coord.coordination import (CurveFamily, FaultCase, Relay, RelaySettings,
                                     coordination_matrix, highest_coordinated_current_a, operate_time_s,
                                     optimize_settings, pickup_multiple)
from relay_coord.scenarios import BACKUP_RELAY, FAULTS, PRIMARY_RELAY


def test_ieee_curve_equation_reference_points():
    relay = Relay("test", ct_primary_a=5.0, ct_secondary_a=5.0,
                  load_current_primary_a=1.0,
                  pickup_candidates_secondary_a=(1.0,),
                  curve=CurveFamily.IEEE_VERY_INVERSE)
    settings = RelaySettings(pickup_secondary_a=1.0, tds=1.0)
    assert operate_time_s(4.0, relay, settings) == pytest.approx(1.7983333333, abs=1e-8)


def test_pickup_multiple_converts_ct_primary_fault_to_secondary():
    assert pickup_multiple(4000.0, PRIMARY_RELAY,
                           RelaySettings(5.0, 1.0)) == pytest.approx(10.0)


def test_optimizer_selects_load_safe_sensitive_coordinated_settings():
    primary, backup = optimize_settings(FAULTS, PRIMARY_RELAY, BACKUP_RELAY, 0.30)
    assert primary.pickup_secondary_a >= PRIMARY_RELAY.minimum_load_safe_pickup_secondary_a
    assert backup.pickup_secondary_a >= BACKUP_RELAY.minimum_load_safe_pickup_secondary_a
    assert all(pickup_multiple(f.symmetrical_current_primary_a, PRIMARY_RELAY, primary) > 1
               for f in FAULTS)
    assert all(pickup_multiple(f.symmetrical_current_primary_a, BACKUP_RELAY, backup) > 1
               for f in FAULTS)
    rows = coordination_matrix(FAULTS, PRIMARY_RELAY, BACKUP_RELAY,
                               primary, backup, minimum_margin_s=0.30)
    assert all(row["coordinated"] for row in rows)
    assert min(row["coordination_margin_s"] for row in rows) >= 0.30 - 1e-8


def test_uncoordinated_settings_flag_miscoordination():
    rows = coordination_matrix(
        FAULTS, PRIMARY_RELAY, BACKUP_RELAY,
        RelaySettings(6.5, 1.0), RelaySettings(3.5, 0.5),
        minimum_margin_s=0.30)
    assert any(not row["coordinated"] for row in rows)


def test_optimizer_refuses_no_load_safe_pickup():
    relay = Relay("overloaded", ct_primary_a=400.0, load_current_primary_a=500.0,
                  pickup_candidates_secondary_a=(5.0,))
    with pytest.raises(ValueError, match="load-safe"):
        optimize_settings(FAULTS, relay, BACKUP_RELAY)


def test_fault_below_pickup_does_not_trip():
    assert operate_time_s(500.0, PRIMARY_RELAY, RelaySettings(6.5, 1.0)) == float("inf")


@pytest.mark.parametrize("curve,multiple,expected", [
    # t = A/(M^p - 1) + B, worked by hand from the published constants.
    (CurveFamily.IEEE_MODERATELY_INVERSE, 2.0, 0.0515 / 0.01395947979 + 0.1140),
    (CurveFamily.IEEE_VERY_INVERSE, 5.0, 19.61 / 24 + 0.4910),
    (CurveFamily.IEEE_EXTREMELY_INVERSE, 10.0, 28.2 / 99 + 0.1217)])
def test_each_curve_family(curve, multiple, expected):
    relay = Relay("test", ct_primary_a=5.0, load_current_primary_a=1.0, curve=curve)
    assert operate_time_s(multiple, relay, RelaySettings(1.0, 1.0)) == pytest.approx(expected, rel=1e-7)
    assert operate_time_s(multiple, relay, RelaySettings(1.0, 3.0)) == pytest.approx(3 * expected, rel=1e-7)


def test_optimizer_matches_an_independent_search():
    def time(current, ct, pickup, dial):
        multiple = current * 5.0 / ct / pickup
        return dial * (19.61 / (multiple**2 - 1) + 0.4910)
    currents, dials = (6000.0, 3200.0, 1500.0), [round(0.50 + 0.01 * k, 2) for k in range(151)]
    best = None
    # Load limits: 1.25 x 400 A is 6.25 A on a 400:5 CT and 3.125 A on an 800:5 CT.
    for pickup_p, pickup_b in product((6.5, 7.0, 7.5), (3.5, 4.0, 4.5, 5.0, 5.5, 6.0)):
        for dial_p in dials[:20]:
            primary = [time(i, 400.0, pickup_p, dial_p) for i in currents]
            for dial_b in dials:
                backup = [time(i, 800.0, pickup_b, dial_b) for i in currents]
                if all(b - a >= 0.30 for a, b in zip(primary, backup)):
                    score = sum(primary) / 3 + 1e-3 * sum(backup) / 3
                    if best is None or score < best[0]:
                        best = (score, (pickup_p, dial_p), (pickup_b, dial_b))
                    break
    primary, backup = optimize_settings(FAULTS, PRIMARY_RELAY, BACKUP_RELAY)
    assert (primary.pickup_secondary_a, primary.tds) == pytest.approx(best[1])
    assert (backup.pickup_secondary_a, backup.tds) == pytest.approx(best[2])


def test_result_does_not_depend_on_the_order_of_candidates():
    shuffled = replace(BACKUP_RELAY, tds_candidates=tuple(reversed(BACKUP_RELAY.tds_candidates)))
    assert optimize_settings(FAULTS, PRIMARY_RELAY, shuffled) == optimize_settings(FAULTS, PRIMARY_RELAY, BACKUP_RELAY)


def test_load_margin_is_applied():
    assert PRIMARY_RELAY.minimum_load_safe_pickup_secondary_a == pytest.approx(6.25)
    relay = replace(PRIMARY_RELAY, pickup_candidates_secondary_a=(5.5, 7.0))
    assert optimize_settings(FAULTS, relay, BACKUP_RELAY)[0].pickup_secondary_a == 7.0


def test_fault_barely_above_pickup_is_refused():
    faults = (FAULTS[0], FaultCase("weak", 575.0))
    with pytest.raises(RuntimeError, match="sensitivity"):
        optimize_settings(faults, PRIMARY_RELAY, BACKUP_RELAY)


def test_margin_is_lost_above_the_reported_current():
    settings = optimize_settings(FAULTS, PRIMARY_RELAY, BACKUP_RELAY)
    limit = highest_coordinated_current_a(PRIMARY_RELAY, BACKUP_RELAY, *settings, start_a=6000.0)
    assert 6000.0 < limit < 6500.0
    cases = (FaultCase("below", limit - 1.0), FaultCase("above", limit + 1.0))
    rows = coordination_matrix(cases, PRIMARY_RELAY, BACKUP_RELAY, *settings)
    assert [row["coordinated"] for row in rows] == [True, False]


def test_non_finite_inputs_are_rejected():
    with pytest.raises(ValueError):
        FaultCase("bad", float("nan"))
    with pytest.raises(ValueError):
        replace(PRIMARY_RELAY, ct_primary_a=float("inf"))
