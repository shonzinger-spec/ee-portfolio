from .coordination import FaultCase, Relay

FAULTS = (
    FaultCase("near_bus_fault", 6000.0),
    FaultCase("mid_feeder_fault", 3200.0),
    FaultCase("remote_feeder_fault", 1500.0),
)

PRIMARY_RELAY = Relay(
    name="feeder_main",
    ct_primary_a=400.0,
    load_current_primary_a=400.0,
    pickup_candidates_secondary_a=(6.0, 6.5, 7.0, 7.5),
)
BACKUP_RELAY = Relay(
    name="upstream_backup",
    ct_primary_a=800.0,
    load_current_primary_a=400.0,
    pickup_candidates_secondary_a=(3.0, 3.5, 4.0, 4.5, 5.0, 5.5, 6.0),
)
