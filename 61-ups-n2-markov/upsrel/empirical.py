"""Disclosed illustrative 'empirical' MTBF/MTTR table (hours).

These are plausible textbook-style values used as simulation inputs -
NOT data from any real reliability database (e.g. not IEEE 493 / Telcordia
SR-332 data), and no Tier classification is claimed.
"""

EMPIRICAL = {
    "utility_feed":   {"mtbf_h": 8760.0 * 20, "mttr_h": 4.0},
    "ups_module":     {"mtbf_h": 200_000.0,    "mttr_h": 4.0},
    "battery_string": {"mtbf_h": 100_000.0,    "mttr_h": 8.0},
    "static_switch":  {"mtbf_h": 500_000.0,    "mttr_h": 6.0},
}
