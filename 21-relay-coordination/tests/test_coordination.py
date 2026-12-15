import pytest

from relay_coord.coordination import (CurveFamily, FaultCase, Relay, RelaySettings,
                                     coordination_matrix, operate_time_s,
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
