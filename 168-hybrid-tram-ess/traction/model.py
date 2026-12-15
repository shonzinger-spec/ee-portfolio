"""Battery/ultracapacitor power split with explicit energy and power limits."""

from __future__ import annotations

from dataclasses import dataclass
import math

import numpy as np


@dataclass(frozen=True)
class Config:
    dt_s: float = 1.0
    battery_capacity_kwh: float = 60.0
    battery_min_soc: float = 0.15
    battery_max_soc: float = 0.90
    battery_initial_soc: float = 0.60
    battery_max_power_kw: float = 250.0
    battery_charge_power_kw: float = 120.0
    battery_eta_discharge: float = 0.96
    battery_eta_charge: float = 0.94
    cap_capacity_kwh: float = 2.0
    cap_min_soc: float = 0.10
    cap_max_soc: float = 0.95
    cap_initial_soc: float = 0.50
    cap_max_power_kw: float = 500.0
    cap_eta_discharge: float = 0.98
    cap_eta_charge: float = 0.98
    battery_filter_tau_s: float = 30.0

    def validate(self) -> None:
        vals = (self.dt_s, self.battery_capacity_kwh, self.battery_max_power_kw,
                self.battery_charge_power_kw, self.cap_capacity_kwh, self.cap_max_power_kw,
                self.battery_filter_tau_s)
        if not all(math.isfinite(x) and x > 0 for x in vals):
            raise ValueError("time step, capacities, power limits and filter time must be positive")
        for lo, hi, initial in ((self.battery_min_soc, self.battery_max_soc, self.battery_initial_soc),
                                (self.cap_min_soc, self.cap_max_soc, self.cap_initial_soc)):
            if not (0 <= lo < initial < hi <= 1):
                raise ValueError("initial SOC must lie strictly inside valid SOC bounds")
        for eta in (self.battery_eta_discharge, self.battery_eta_charge,
                    self.cap_eta_discharge, self.cap_eta_charge):
            if not math.isfinite(eta) or not 0 < eta <= 1:
                raise ValueError("charge and discharge efficiencies must be in (0, 1]")


def _clip_store(request_kw: float, energy_kwh: float, capacity_kwh: float, min_soc: float, max_soc: float,
                max_discharge_kw: float, max_charge_kw: float, eta_dis: float, eta_ch: float,
                dt_h: float) -> tuple[float, float]:
    """Return feasible bus power (positive discharge) and updated stored energy."""
    min_e, max_e = min_soc*capacity_kwh, max_soc*capacity_kwh
    discharge_limit = min(max_discharge_kw, max(0.0, (energy_kwh-min_e)*eta_dis/dt_h))
    charge_limit = min(max_charge_kw, max(0.0, (max_e-energy_kwh)/(eta_ch*dt_h)))
    bus_kw = float(np.clip(request_kw, -charge_limit, discharge_limit))
    if bus_kw >= 0:
        updated = energy_kwh - bus_kw*dt_h/eta_dis
    else:
        updated = energy_kwh + (-bus_kw)*dt_h*eta_ch
    return bus_kw, float(np.clip(updated, min_e, max_e))


def simulate(power_demand_kw: np.ndarray, config: Config) -> dict[str, np.ndarray | float]:
    """Simulate a signed duty cycle: positive traction demand, negative regeneration."""
    config.validate()
    demand = np.asarray(power_demand_kw, dtype=float)
    if demand.ndim != 1 or len(demand) == 0 or not np.isfinite(demand).all():
        raise ValueError("power profile must be a non-empty finite one-dimensional array")
    dt_h = config.dt_s/3600.0
    n = len(demand)
    batt_bus = np.zeros(n); cap_bus = np.zeros(n); base_bus = np.zeros(n)
    batt_soc = np.zeros(n+1); cap_soc = np.zeros(n+1); base_soc = np.zeros(n+1)
    batt_energy = config.battery_initial_soc*config.battery_capacity_kwh
    cap_energy = config.cap_initial_soc*config.cap_capacity_kwh
    base_energy = batt_energy
    batt_soc[0], cap_soc[0], base_soc[0] = config.battery_initial_soc, config.cap_initial_soc, config.battery_initial_soc
    filtered = 0.0
    alpha = 1.0 - math.exp(-config.dt_s/config.battery_filter_tau_s)
    unmet = np.zeros(n); curtailed = np.zeros(n)
    for k, p in enumerate(demand):
        filtered += alpha*(p-filtered)
        batt_req = filtered
        # First apply the slow component to the battery, then use cap headroom for fast residuals.
        pb, eb = _clip_store(batt_req, batt_energy, config.battery_capacity_kwh,
                             config.battery_min_soc, config.battery_max_soc,
                             config.battery_max_power_kw, config.battery_charge_power_kw,
                             config.battery_eta_discharge, config.battery_eta_charge, dt_h)
        pc_req = p-pb
        pc, ec = _clip_store(pc_req, cap_energy, config.cap_capacity_kwh,
                             config.cap_min_soc, config.cap_max_soc,
                             config.cap_max_power_kw, config.cap_max_power_kw,
                             config.cap_eta_discharge, config.cap_eta_charge, dt_h)
        # If the ultracap hits a limit, let the battery take any remaining feasible power.
        residual = p-pb-pc
        if abs(pb) < 1e-9 or abs(residual) < 1e-9 or pb*residual >= 0:
            pb_extra, eb2 = _clip_store(residual, eb, config.battery_capacity_kwh,
                                        config.battery_min_soc, config.battery_max_soc,
                                        max(0.0, config.battery_max_power_kw-max(pb, 0.0)),
                                        max(0.0, config.battery_charge_power_kw-max(-pb, 0.0)),
                                        config.battery_eta_discharge, config.battery_eta_charge, dt_h)
        else:
            # Avoid simultaneous charging and discharging when the filtered battery
            # request has not yet reversed sign; expose the unmet/curtailed residual.
            pb_extra, eb2 = 0.0, eb
        pb += pb_extra; eb = eb2
        residual = p-pb-pc
        base, base_energy = _clip_store(float(p), base_energy, config.battery_capacity_kwh,
                                        config.battery_min_soc, config.battery_max_soc,
                                        config.battery_max_power_kw, config.battery_charge_power_kw,
                                        config.battery_eta_discharge, config.battery_eta_charge, dt_h)
        batt_bus[k], cap_bus[k], base_bus[k] = pb, pc, base
        batt_energy, cap_energy = eb, ec
        batt_soc[k+1] = batt_energy/config.battery_capacity_kwh
        cap_soc[k+1] = cap_energy/config.cap_capacity_kwh
        base_soc[k+1] = base_energy/config.battery_capacity_kwh
        unmet[k] = max(0.0, residual)
        curtailed[k] = max(0.0, -residual)
    batt_throughput = float(np.sum(np.abs(batt_bus))*dt_h)
    base_throughput = float(np.sum(np.abs(base_bus))*dt_h)
    usable_battery_kwh = config.battery_capacity_kwh*(config.battery_max_soc-config.battery_min_soc)
    batt_efc = batt_throughput/(2*usable_battery_kwh)
    base_efc = base_throughput/(2*usable_battery_kwh)
    extension = 0.0 if base_efc <= 1e-15 else 100.0*(1.0-batt_efc/base_efc)
    batt_losses = float(np.sum(np.where(batt_bus >= 0,
                                        batt_bus*(1/config.battery_eta_discharge-1),
                                        -batt_bus*(1-config.battery_eta_charge)))*dt_h)
    cap_losses = float(np.sum(np.where(cap_bus >= 0,
                                       cap_bus*(1/config.cap_eta_discharge-1),
                                       -cap_bus*(1-config.cap_eta_charge)))*dt_h)
    storage_delta = (batt_energy-config.battery_initial_soc*config.battery_capacity_kwh
                     +cap_energy-config.cap_initial_soc*config.cap_capacity_kwh)
    storage_bus_energy = float(np.sum(batt_bus+cap_bus)*dt_h)
    balance_error = storage_delta + storage_bus_energy + batt_losses + cap_losses
    return {"time_s": np.arange(n)*config.dt_s, "power_demand_kw": demand,
            "battery_power_kw": batt_bus, "cap_power_kw": cap_bus, "battery_only_power_kw": base_bus,
            "battery_soc": batt_soc[:-1], "battery_soc_end": batt_soc[1:],
            "cap_soc": cap_soc[:-1], "cap_soc_end": cap_soc[1:],
            "battery_only_soc": base_soc[:-1], "unmet_power_kw": unmet,
            "curtailed_regen_kw": curtailed, "battery_throughput_kwh": batt_throughput,
            "battery_only_throughput_kwh": base_throughput,
            "battery_equivalent_full_cycles": batt_efc, "battery_only_equivalent_full_cycles": base_efc,
            "battery_cycle_throughput_reduction_pct_proxy": extension,
            "battery_peak_power_kw": float(np.max(np.abs(batt_bus))),
            "battery_only_peak_power_kw": float(np.max(np.abs(base_bus))),
            "net_storage_energy_change_kwh": float(storage_delta),
            "storage_conversion_losses_kwh": batt_losses+cap_losses,
            "storage_energy_balance_error_kwh": float(balance_error)}
