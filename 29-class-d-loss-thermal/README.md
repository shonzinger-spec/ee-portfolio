# 29 - Synthetic Class-D half-bridge loss and thermal calculator

## In plain words

**Why does a switching amplifier warm up even when its output sounds clean?**

1. The simulation turns the audio signal into switching pulses and passes them through an output filter.
2. It adds losses from conducting current, switching the transistors and driving their gates. The thermal model feeds temperature changes back into the loss calculation.
3. Compare efficiency at low and high output levels. Some switching costs remain even when the amplifier delivers little useful power.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#29)**

[![Class-D amplifier losses · Efficiency · Input amplitude](../docs/motion/29.gif)](https://shonzinger-spec.github.io/ee-portfolio/#29)

## Simulation output

![Efficiency sweep](docs/img/efficiency_sweep.png)

![Loss breakdown](docs/img/loss_breakdown.png)

![Sweeps](docs/img/sweeps.png)

![Thermal feedback](docs/img/thermal_feedback.png)

## Design and test details

- **What it is:** a deterministic Python simulator for a hypothetical three-level Class-D half-bridge amplifier. It turns a sine-wave command into a switching waveform, runs that waveform through an LC output filter with capacitor ESR, accounts for each loss bucket, and then heats the switching devices until their temperature-dependent on-resistance and temperature agree.
- **Why it matters:** amplifier design is a trade-off. A lower on-resistance reduces conduction heat, but a hotter device raises its resistance again. Faster switching can make the output easier to filter, but it also increases transition loss and gate-drive demand. A model that shows those links in one place is more useful than separate spreadsheets that can silently disagree.
- **What was done:** I built a three-level PWM modulator, an RK4 LC/ESR filter state model, duty-weighted high-side and low-side conduction losses, explicit gate-drive, `Eoss`, and output-capacitance losses, inductor copper and core proxies, capacitor ESR loss, an independent source-side input-power path, and a two-device thermal fixed point.
- **What it is not:** this is not amplifier hardware, a vendor-device model, a measured-data reconstruction, a thermal-safety rating, a compliance study, or a prediction of a real product's efficiency. Every parameter is a synthetic screening assumption.

## Model scope and important definitions

The validation log prints the complete parameter set and the equations used by the implementation. The synthetic bridge uses symmetric split rails at `+Vbus/2` and `-Vbus/2`; `dc_bus_voltage_v=48.0 V` is the rail-to-rail voltage. The output-capacitance equation therefore uses the full `Vbus^2` rail-to-rail switching voltage.

The zero PWM state is an **abstract lossless clamp** that carries the inductor current without a semiconductor loss bucket. It is not a body diode, synchronous rectifier, clamp MOSFET, or freewheel-equivalent hardware model.

The high-side and low-side conduction losses use the measured conduction duty. For the default case, the duty factors are `high=0.198125`, `low=0.19875`, and `lossless_clamp=0.603125`; the abstract clamp's conduction-interval RMS current is `3.894786445900323 A`. The reported device RMS currents include the complete analysis window, with off-state intervals counted as zero.

Core ripple and peak current use sampled boundary-current states rather than interval averages. The default mean per-switch-cycle ripple is `1.146469686422097 A`, and the sampled absolute peak is `5.97872821546663 A`.

Capacitor ESR is part of the filter state equations. The model stores the capacitor's internal voltage and uses:

- `i_C = (R_load * i_L - v_C) / (R_load + R_ESR)`
- `v_out = v_C + R_ESR * i_C`
- `C * dv_C/dt = i_C`

The source-side input-power path recomputes conduction and transition power from waveform and event quantities. It does not read the reported loss buckets. The separate loss-bucket path therefore remains testable: omitting or miscounting a bucket changes the bucket-reconciliation residual instead of cancelling algebraically.

The thermal case-to-ambient path combines the synthetic case path and ambient-convection path in parallel. The effective path is `0.181818182 C/W`, and the junction equations are checked separately for the high-side and low-side devices.

## Model results

All values in this table are verbatim from `docs/main_py.log`. They describe only this synthetic model.

| Quantity | Synthetic-model result | Log source |
|---|---:|---|
| Output power | 16.114522377288232 W | `METRIC output_power_w` |
| Total input power | 22.862581344214764 W | `METRIC total_input_power_w` |
| Simulated efficiency | 70.48426481100705% | `METRIC efficiency_percent` |
| Aggregate loss | 6.747889058678682 W | `METRIC total_loss_w` |
| MOSFET conduction loss | 0.07918376083065903 W | `METRIC mosfet_conduction_w` |
| Gate-drive supply loss | 0.018000000000000002 W | `METRIC gate_supply_power_w` |
| `Eoss` loss | 4.0 W | `METRIC switching_eoss_w` |
| Output-capacitance loss | 1.1520000000000001 W | `METRIC output_capacitance_loss_w` |
| Inductor copper loss | 1.077119455298825 W | `METRIC inductor_copper_w` |
| Empirical core loss | 0.08065259907793189 W | `METRIC core_loss_w` |
| Capacitor ESR loss | 0.34093324347126586 W | `METRIC capacitor_esr_w` |
| High-side junction temperature | 29.79756173431022 C | `METRIC high_junction_temperature_c` |
| Low-side junction temperature | 29.951462547001398 C | `METRIC low_junction_temperature_c` |
| Full-ledger residual | 5.622075843463633e-05 W | `METRIC ledger_residual_w` |
| Loss-bucket reconciliation residual | 1.6653345369377348e-15 W | `METRIC loss_bucket_reconciliation_residual_w` |
| Independent filter residual | 0.00031919314923094564% | `METRIC filter_energy_residual_percent` |
| First-ten-harmonic THD metric | 1.2526518526914256% | `METRIC output_thd_percent` |

The loss ledger is explicit rather than hidden in an efficiency number:

- `P_gate = 0.018000000000000002 W` comes from total gate charge, gate-drive voltage, and the measured turn-on rate.
- `P_Eoss = 4.0 W` is split between the high-side and low-side devices.
- `P_Cout = 1.1520000000000001 W` is split between the high-side and low-side devices.
- `P_inductor_copper = 1.077119455298825 W` and `P_capacitor_ESR = 0.34093324347126586 W` are separate passive buckets.
- The gate-drive supply is reported separately from the main bridge input.

The energy check does not force closure. It independently computes the bridge-port power, output power, passive losses, and endpoint LC stored-energy change. The full-ledger residual is `5.622075843463633e-05 W`, while the source-side-versus-loss-bucket reconciliation residual is `1.6653345369377348e-15 W`. Doubling the switching-waveform integration resolution reduces the filter residual from `5.622075843463633e-05 W` to `1.3920103658342925e-05 W`.

### Trade-offs exposed by the model

- **Conduction versus temperature:** the temperature-feedback check compares `baseline_rds_mohm=18.345424` with `hot_rds_mohm=19.729141`. A larger temperature coefficient raises resistance, loss, and junction temperature together.
- **Transition frequency versus loss:** each device's `Eoss` and output-capacitance terms scale with its own turn-on plus turn-off event rate. Gate-drive loss instead follows turn-on events only.
- **Filter components versus passive heat:** the copper and ESR terms use the simulated RMS currents. The core proxy reacts to per-switch-cycle inductor ripple, not just load current.
- **Load and level sweeps:** the load sweep reports `4.0ohm=31.310192W, 8.0ohm=16.114522W, 16.0ohm=8.169841W`; the level sweep reports `0.2=2.072802W, 0.4=7.458757W, 0.6=16.114522W, 0.8=28.352260W`. These are model outputs, not amplifier ratings.

## Verification

### Validation script

`python3 main.py` runs the named checks, writes machine-readable `METRIC` lines, and creates the figures. The following is copied verbatim from `docs/main_py.log`.

```
$ python3 main.py   # 2026-12-14, Python 3.13.2, numpy 2.2.6, matplotlib 3.10.8
configuration (synthetic assumptions):
  bus: dc_bus_voltage_v=48.0 V (rail-to-rail; rails are +/-Vbus/2)
  switching: switching_frequency_hz=100000.0 Hz
  devices: rds_on_25c_ohm=0.018, rds_temperature_coefficient_per_c=0.004
  gate drive: total_gate_charge_coulomb=1.8e-08 C, gate_drive_voltage_v=10.0 V
  device losses: eoss_per_transition_j=2e-05 J, high_side_output_capacitance_f=5e-09 F, low_side_output_capacitance_f=5e-09 F
  filter: inductance_h=4.7e-05 H, series_resistance_ohm=0.08 ohm, capacitance_f=4.7e-05 F, esr_ohm=0.03 ohm
  core proxy: turns=12, core_area_m2=2.5e-05 m^2, core_volume_m3=2.5e-06 m^3, core_loss_coefficient=0.01
  core exponents: core_frequency_exponent=1.6, core_flux_exponent=2.0
  thermal: ambient_temperature_c=25.0 C, junction_to_case_c_per_w=1.5, case_to_ambient_c_per_w=2.0, ambient_convection_c_per_w=0.2, driver_to_ambient_c_per_w=8.0, inductor_to_ambient_c_per_w=6.0, convergence_tolerance_c=1e-06, maximum_iterations=100
  solver: core_loss_iteration_limit=12, core_loss_relative_tolerance=1e-06, energy_closure_tolerance_relative=0.01
  waveform and load: load_resistance_ohm=8.0 ohm, audio_frequency_hz=1000.0 Hz, input_amplitude=0.6, oversample_per_switch=32, transient_audio_cycles=8, carrier_phase_offset=0.0
model equations (implemented exactly as shown):
  bridge rails = +Vbus/2 and -Vbus/2; Vbus is rail-to-rail
  v_switch = state * Vbus/2
  Rds(T) = Rds25 * (1 + alpha * (T - 25 C))
  P_cond = Rds(T) * I_rms,conduction^2 * conduction_duty
  P_gate = Qg * Vdrive * gate_on_rate
  P_Eoss = Eoss_per_transition * transition_rate
  P_Cout = 0.5 * Cout * Vbus^2 * transition_rate
  B_pk-pk = L * DeltaI / (turns * core_area)
  P_core = k_core * f_switch^frequency_exponent * B^flux_exponent * core_volume
  i_C = (R_load * i_L - v_C) / (R_load + R_ESR)
  v_out = v_C + R_ESR * i_C
  L * di_L/dt = v_switch - R_series,total * i_L - v_out
  C * dv_C/dt = i_C
  R_series,total = R_copper + R_core,equivalent
  P_bridge_ideal = mean(v_switch * i_L) over one audio cycle
  P_bus = P_bridge_ideal + P_cond,source + P_Eoss,source + P_Cout,source
  P_total_input = P_bus + P_gate
  ledger residual = P_total_input - P_output - P_losses - dE_LC/dt
  R_case,ambient,effective = 1 / (1/R_case_ambient + 1/R_conv)
  T_case = T_ambient + (P_high_device + P_low_device) * R_case,ambient,effective
  T_junction = T_case + P_device * R_junction_case
  THD = sqrt(sum(h=2..10, V_h^2)) / V_1
  zero PWM state: abstract lossless clamp carries i_L and adds no device loss
Class-D amplifier loss and thermal calculator - deterministic validation
configuration: synthetic half-bridge, LC filter, and thermal assumptions
model scope: reduced-order simulation; no hardware or vendor-device data
[1] PWM, half-bridge, and waveform checks
  P01 three-level PWM uses positive, zero, and negative states   levels=(-1, 0, 1)                                PASS
  P02 both half-bridge devices carry nonzero RMS current         high=1.473130 A, low=1.464534 A                  PASS
  P03 zero input produces zero output and zero loss              output=0.000000000000 W                          PASS
  P04 sine input produces finite positive AC output              output_rms=11.354126 V                           PASS
  P05 three switch-state duty factors partition one analysis cycle high=0.198125, low=0.198750, lossless_clamp=0.603125 PASS
[2] Explicit loss-bucket and device-accounting checks
  L01 every aggregate and per-device loss bucket is non-negative aggregate_buckets=7, device_buckets=8            PASS
  L02 aggregate losses equal the explicit high- and low-side sums total_loss=6.747889059 W                         PASS
  L03 loss bucket sum equals the reported total loss             total_w=6.747889059                              PASS
  L04 gate-drive loss follows Qg, Vdrive, and turn-on rate       gate_supply_w=0.018000000                        PASS
  L05 per-device Eoss loss follows transition count and energy   eoss_w=4.000000000                               PASS
  L06 per-device output-capacitance loss follows transition count output_cout_w=1.152000000                        PASS
  L07 empirical core-loss proxy follows flux, frequency, and volume core_loss_w=0.080652599, flux_t=0.179613584      PASS
  L08 inductor copper and capacitor ESR losses are positive      copper_w=1.077119455, esr_w=0.340933243          PASS
  L09 device conduction loss includes the measured conduction duty high=0.039811610 W, low=0.039372151 W            PASS
  L10 capacitor ESR changes both filter dynamics and dissipation esr_output_w=16.114522377, zero_esr_output_w=16.124421526 PASS
  L11 inductor copper loss follows resistance times RMS current squared copper_w=1.077119455                             PASS
  L12 capacitor ESR loss follows resistance times RMS current squared esr_w=0.340933243                                PASS
[3] Independent energy-ledger checks
  E01 independent source input, losses, output, and energy close the ledger ledger_residual_w=0.000056220758                 PASS
  E02 independent filter energy residual stays below one percent filter_residual_percent=0.000319                 PASS
  E03 source-side bus input reconciles waveform and event equations dc_bus_input_w=22.844581344215                   PASS
[4] Thermal fixed-point checks
  T01 temperature-dependent loss fixed point converges           iterations=3, residual_c=0.000000409052          PASS
  T02 junction, case, driver, inductor, and ambient order correctly high_junction_c=29.797562, low_junction_c=29.951463 PASS
  T03 a larger Rds-on temperature coefficient feeds back into heat baseline_rds_mohm=18.345424, hot_rds_mohm=19.729141 PASS
  T04 a higher ambient temperature raises both junction temperatures baseline_high_c=29.797562, warm_high_c=39.800471 PASS
  T05 case path and per-device junction equations match the thermal model effective_case_path_c_per_w=0.181818182          PASS
[5] Parametric sweep checks
  S01 load sweep output power falls as resistance rises          4.0ohm=31.310192W, 8.0ohm=16.114522W, 16.0ohm=8.169841W PASS
  S02 output-level sweep power rises with input amplitude        0.2=2.072802W, 0.4=7.458757W, 0.6=16.114522W, 0.8=28.352260W PASS
[6] Boundary and configuration checks
  Q01 all headline model results are finite                      efficiency_percent=70.484265                     PASS
  Q02 invalid normalized input amplitude is rejected             input_amplitude=1.1 raises ValueError            PASS
  Q03 a non-integer carrier-to-audio ratio is rejected           switching/audio=100.5 raises ValueError          PASS
  Q04 zero core coefficient removes the core-loss bucket         zero_coefficient_core_loss_w=0.000000000         PASS
  Q05 each device has balanced turn-on and turn-off events       high=49/49, low=51/51                            PASS
  Q06 zero gate charge removes the gate-drive supply loss        zero_charge_gate_w=0.000000000                   PASS
  Q07 simulated efficiency equals output power divided by total input efficiency_percent=70.484265                     PASS
  Q08 LC stored-energy rate follows the endpoint energy change   energy_storage_rate_w=0.000113687489             PASS
  Q09 doubling integration resolution reduces the filter energy residual baseline_residual_w=0.000056220758, fine_residual_w=0.000013920104 PASS
  Q10 minimum permitted oversampling produces a valid finite result oversample=16, output_power_w=17.180783914       PASS
  Q11 THD uses the audio fundamental and a Nyquist-safe harmonic set fundamental_bin=1, harmonics=9, thd_percent=1.252652 PASS
  Q12 integer-valued configuration fields reject floats and bools oversample=16.0, transient=4.0, and bool inputs raise ValueError PASS
METRIC p01_passed 1
METRIC pwm_levels 3
METRIC p02_passed 1
METRIC high_side_rms_current_a 1.4731297010659048
METRIC low_side_rms_current_a 1.464534378227963
METRIC p03_passed 1
METRIC zero_input_output_power_w 0.0
METRIC p04_passed 1
METRIC output_rms_v 11.354126079021047
METRIC output_power_w 16.114522377288232
METRIC p05_passed 1
METRIC zero_state_lossless_clamp_duty_factor 0.603125
METRIC zero_state_lossless_clamp_conduction_interval_rms_current_a 3.894786445900323
METRIC l01_passed 1
METRIC loss_bucket_count 15
METRIC l02_passed 1
METRIC l03_passed 1
METRIC total_loss_w 6.747889058678682
METRIC l04_passed 1
METRIC gate_supply_power_w 0.018000000000000002
METRIC l05_passed 1
METRIC switching_eoss_w 4.0
METRIC l06_passed 1
METRIC output_capacitance_loss_w 1.1520000000000001
METRIC l07_passed 1
METRIC core_loss_w 0.08065259907793189
METRIC core_flux_density_t 0.1796135842061285
METRIC core_ripple_current_a 1.146469686422097
METRIC peak_inductor_current_a 5.97872821546663
METRIC core_iterations 4
METRIC l08_passed 1
METRIC inductor_copper_w 1.077119455298825
METRIC capacitor_esr_w 0.34093324347126586
METRIC l09_passed 1
METRIC mosfet_conduction_w 0.07918376083065903
METRIC high_side_conduction_duty_factor 0.198125
METRIC low_side_conduction_duty_factor 0.19875
METRIC l10_passed 1
METRIC l11_passed 1
METRIC inductor_rms_current_a 3.669331436547442
METRIC l12_passed 1
METRIC capacitor_rms_current_a 3.371118723664623
METRIC e01_passed 1
METRIC ledger_residual_w 5.622075843463633e-05
METRIC loss_bucket_reconciliation_residual_w 1.6653345369377348e-15
METRIC energy_residual_percent 0.00031919314923094564
METRIC e02_passed 1
METRIC filter_energy_residual_percent 0.00031919314923094564
METRIC e03_passed 1
METRIC dc_bus_input_w 22.844581344214763
METRIC source_side_conduction_w 0.07918376083065902
METRIC source_side_transition_w 5.152
METRIC t01_passed 1
METRIC thermal_iterations 3
METRIC thermal_residual_c 4.090516370069963e-07
METRIC t02_passed 1
METRIC high_junction_temperature_c 29.79756173431022
METRIC low_junction_temperature_c 29.951462547001398
METRIC case_temperature_c 25.951124320151028
METRIC t03_passed 1
METRIC hot_rds_on_mohm 19.72914078266874
METRIC t04_passed 1
METRIC t05_passed 1
METRIC effective_case_to_ambient_c_per_w 0.18181818181818182
METRIC s01_passed 1
METRIC load_sweep_cases 3
METRIC s02_passed 1
METRIC level_sweep_cases 4
METRIC q01_passed 1
METRIC efficiency_percent 70.48426481100705
METRIC output_thd_percent 1.2526518526914256
METRIC output_dc_offset_v -0.014862249702040913
METRIC total_input_power_w 22.862581344214764
METRIC q02_passed 1
METRIC q03_passed 1
METRIC q04_passed 1
METRIC q05_passed 1
METRIC high_side_transitions 98
METRIC low_side_transitions 102
METRIC q06_passed 1
METRIC q07_passed 1
METRIC q08_passed 1
METRIC energy_storage_rate_w 0.00011368748941526733
METRIC q09_passed 1
METRIC fine_filter_energy_residual_w 1.3920103658342925e-05
METRIC q10_passed 1
METRIC q11_passed 1
METRIC output_thd_fundamental_bin 1
METRIC output_thd_harmonic_count 9
METRIC q12_passed 1
39/39 checks passed
FIGURE docs/img/loss_breakdown.png
FIGURE docs/img/sweeps.png
FIGURE docs/img/efficiency_sweep.png
FIGURE docs/img/thermal_feedback.png
exit code 0
```

### Unit and regression tests

`python3 -m pytest -v` runs the focused suite. The following is copied verbatim from `docs/pytest.log`.

```
$ python3 -m pytest -v   # 2026-12-14, Python 3.13.2, pytest 9.0.2
============================= test session starts ==============================
platform darwin -- Python 3.13.2, pytest-9.0.2, pluggy-1.6.0 -- /Library/Frameworks/Python.framework/Versions/3.13/bin/python3
cachedir: .pytest_cache
rootdir: /Users/shonzinger/Career/ee-portfolio-projects/29-class-d-loss-thermal
configfile: pytest.ini
testpaths: tests
plugins: asyncio-1.4.0, anyio-4.13.0
asyncio: mode=Mode.STRICT, debug=False, asyncio_default_fixture_loop_scope=None, asyncio_default_test_loop_scope=function
collecting ... collected 54 items

tests/test_model.py::test_default_configuration_is_self_consistent PASSED [  1%]
tests/test_model.py::test_nonpositive_load_is_rejected PASSED            [  3%]
tests/test_model.py::test_nonpositive_audio_frequency_is_rejected PASSED [  5%]
tests/test_model.py::test_out_of_range_amplitude_is_rejected PASSED      [  7%]
tests/test_model.py::test_odd_oversample_is_rejected PASSED              [  9%]
tests/test_model.py::test_short_transient_is_rejected PASSED             [ 11%]
tests/test_model.py::test_noninteger_oversample_is_rejected PASSED       [ 12%]
tests/test_model.py::test_noninteger_transient_is_rejected PASSED        [ 14%]
tests/test_model.py::test_boolean_integer_fields_are_rejected PASSED     [ 16%]
tests/test_model.py::test_noninteger_carrier_ratio_is_rejected PASSED    [ 18%]
tests/test_model.py::test_negative_device_parameter_is_rejected PASSED   [ 20%]
tests/test_model.py::test_negative_filter_parameter_is_rejected PASSED   [ 22%]
tests/test_model.py::test_negative_thermal_parameter_is_rejected PASSED  [ 24%]
tests/test_model.py::test_simulate_rejects_wrong_config_type PASSED      [ 25%]
tests/test_model.py::test_pwm_contains_all_three_levels PASSED           [ 27%]
tests/test_model.py::test_both_devices_have_positive_rms_current PASSED  [ 29%]
tests/test_model.py::test_zero_input_has_zero_output_and_losses PASSED   [ 31%]
tests/test_model.py::test_nonzero_input_has_positive_output PASSED       [ 33%]
tests/test_model.py::test_simulation_is_deterministic PASSED             [ 35%]
tests/test_model.py::test_all_loss_buckets_are_nonnegative PASSED        [ 37%]
tests/test_model.py::test_aggregate_losses_equal_device_sums PASSED      [ 38%]
tests/test_model.py::test_total_loss_equals_bucket_sum PASSED            [ 40%]
tests/test_model.py::test_each_device_total_equals_its_buckets PASSED    [ 42%]
tests/test_model.py::test_gate_drive_follows_equation PASSED             [ 44%]
tests/test_model.py::test_eoss_follows_transition_equation PASSED        [ 46%]
tests/test_model.py::test_output_capacitance_follows_transition_equation PASSED [ 48%]
tests/test_model.py::test_core_loss_follows_empirical_law PASSED         [ 50%]
tests/test_model.py::test_zero_core_coefficient_removes_core_loss PASSED [ 51%]
tests/test_model.py::test_energy_ledger_closes PASSED                    [ 53%]
tests/test_model.py::test_ledger_residual_matches_filter_residual PASSED [ 55%]
tests/test_model.py::test_thermal_fixed_point_converges PASSED           [ 57%]
tests/test_model.py::test_thermal_temperatures_are_ordered PASSED        [ 59%]
tests/test_model.py::test_rds_temperature_coefficient_feeds_back PASSED  [ 61%]
tests/test_model.py::test_ambient_temperature_feeds_back PASSED          [ 62%]
tests/test_model.py::test_load_sweep_has_expected_direction PASSED       [ 64%]
tests/test_model.py::test_output_level_sweep_has_expected_direction PASSED [ 66%]
tests/test_model.py::test_sweeps_reject_empty_lists PASSED               [ 68%]
tests/test_model.py::test_result_serialization_contains_headline_fields PASSED [ 70%]
tests/test_model.py::test_headline_quality_metrics_are_finite PASSED     [ 72%]
tests/test_model.py::test_transition_counts_are_balanced PASSED          [ 74%]
tests/test_model.py::test_conduction_loss_includes_measured_duty_factor PASSED [ 75%]
tests/test_model.py::test_state_duties_partition_and_zero_state_uses_abstract_clamp PASSED [ 77%]
tests/test_model.py::test_source_side_input_reconciles_independent_equations PASSED [ 79%]
tests/test_model.py::test_thd_uses_audio_fundamental_bin PASSED          [ 81%]
tests/test_model.py::test_pure_audio_sine_has_zero_reported_thd PASSED   [ 83%]
tests/test_model.py::test_minimum_permitted_oversampling_is_supported PASSED [ 85%]
tests/test_model.py::test_capacitor_esr_changes_filter_dynamics PASSED   [ 87%]
tests/test_model.py::test_thermal_case_path_is_parallel_and_case_equation_matches PASSED [ 88%]
tests/test_model.py::test_doubling_oversampling_reduces_filter_residual PASSED [ 90%]
tests/test_model.py::test_inductor_copper_loss_reconstructs_from_rms_current PASSED [ 92%]
tests/test_model.py::test_capacitor_esr_loss_reconstructs_from_rms_current PASSED [ 94%]
tests/test_model.py::test_core_ripple_and_peak_use_boundary_currents PASSED [ 96%]
tests/test_model.py::test_analysis_window_uses_equal_carrier_phase_boundaries PASSED [ 98%]
tests/test_model.py::test_bridge_power_uses_interval_average_current PASSED [100%]

============================== 54 passed in 6.36s ==============================
exit code 0
```

### Negative gate

Each mutant breaks one safeguard. A crash does not count as a catch; a named `FAIL` must occur. The following is copied verbatim from `docs/negative_gate.log`.

```
$ python3 tools/negative_gate.py   # 2026-12-14, Python 3.13.2, numpy 2.2.6
Class-D loss and thermal model 29 - negative gate
a mutant counts as caught only when a named check reports FAIL
baseline: all checks pass
  M1   three-level PWM zero state removed             caught     failing: P01, P03, P05, S02
  M2   gate-drive supply loss omitted                 caught     failing: L04, E01
  M3   per-device Eoss loss omitted                   caught     failing: L05, E01
  M4   output-capacitance loss omitted                caught     failing: L06, E01
  M5   empirical core-loss proxy forced to zero       caught     failing: L07
  M6   inductor ripple mismeasured as zero            caught     failing: L07
  M7   Rds(on) temperature feedback disabled          caught     failing: T03
  M8   LC stored-energy term omitted                  caught     failing: Q08
  M9   load-sweep order reversed                      caught     failing: S01
  M10  efficiency power ratio replaced                caught     failing: Q07
  M11  device conduction duty factor omitted          caught     failing: L09, E01, T05
  M12  carrier bin used as audio fundamental          caught     failing: Q10, Q11
  M13  source transition power double-counted         caught     failing: E01, E03
  M14  case thermal paths changed to series           caught     failing: T05
  M15  inductor copper-loss bucket omitted            caught     failing: L08, L11, E01, E02
  M16  capacitor ESR-loss bucket omitted              caught     failing: L08, L12, E01, E02

16/16 mutants caught
exit code 0
```

## Figures

| File | Shows |
|---|---|
| `docs/img/loss_breakdown.png` | The aggregate loss buckets for the default synthetic case. |
| `docs/img/sweeps.png` | Output power versus load resistance and normalized input level. |
| `docs/img/efficiency_sweep.png` | Simulated-model efficiency versus load resistance and normalized input level. |
| `docs/img/thermal_feedback.png` | High- and low-side junction temperature versus load resistance. |

## Limitations

- The PWM and filter parameters, device constants, core coefficient, and thermal resistances are synthetic educational assumptions. They are not measured values or vendor calibration.
- The zero PWM state is an abstract lossless clamp. Body-diode conduction, reverse recovery, dead time, shoot-through, gate-driver impedance, layout inductance, and EMI are outside the model.
- The loss model treats the explicit `Eoss` term as a transition-energy proxy. It does not reconstruct a datasheet switching-loss waveform.
- The core law is an empirical screening proxy. It does not predict a specific ferrite material, core size, or winding loss.
- The thermal result is a steady-state fixed point, not a transient temperature history.
- The THD metric sums harmonics two through ten from one complete simulated audio cycle. Its `1.2526518526914256%` value is specific to the simple synthetic filter and is not an amplifier performance claim.
- The residual `0.00031919314923094564%` is numerical integration error in the reduced-order filter, not a concealed loss bucket.
- No result here establishes hardware suitability, compliance, safety, reliability, or efficiency for a real product.

## Credits and tools

- **Author:** Shon Zinger defined the portfolio scope and evidence gates, reviewed the modeling choices, and remains responsible for the design and verification decisions.
- **AI assistance:** Claude implemented the Python model, checks, pytest suite, mutation gate, figures, and documentation under the author's direction. Independent fresh-context review found THD, duty-weighting, ledger, ESR, phase, thermal-topology, ripple, validation, documentation, and mutation-coverage defects; those findings were fixed and re-verified before release.
- Python, NumPy, Matplotlib, and pytest.
- No vendor model, measured amplifier dataset, proprietary dataset, or hardware result is included.

## Project layout

```
class_d_amp/model.py          PWM, LC/ESR filter, per-device losses, energy ledger, thermal fixed point
class_d_amp/__init__.py       public package exports
main.py                       named validation checks, metrics, and figures
tests/test_model.py           focused unit and regression tests
tools/negative_gate.py        isolated mutants caught by named failures
docs/main_py.log              generated validation evidence
docs/pytest.log               generated pytest evidence
docs/negative_gate.log        generated mutation evidence
docs/img/                     generated loss, sweep, efficiency, and thermal figures
requirements.txt              Python dependencies
pytest.ini                    pytest configuration
REVIEW_RECORD.md              independent review findings, fixes, and final verdict
```

*(simulated, open source)*
