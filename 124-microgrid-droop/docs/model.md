# Droop model and limitations

## Dynamic equations

Each generator's active-power command follows P-f droop:
Pcmd_i = clip(Pref_i - (f-f0)/mp_i). Its power output tracks that command through a first-order lag. Aggregate frequency follows a swing-like balance:
M df/dt = sum(P_i) - Pload - D(f-f0).

Reactive-power commands follow Q-V droop:
Qcmd_i = clip(Qref_i - (V-V0)/nq_i), with a first-order Q response. Common-bus voltage follows a reduced first-order relation:
tauV dV/dt = V0 + kq(sum(Q_i)-Qload)-V.
Load steps are applied as discontinuities at configured times; the integrator restarts across each step.

P-f and Q-V droop are standard grid-forming sharing characteristics; see the open-access droop-control study at https://www.frontiersin.org/journals/energy-research/articles/10.3389/fenrg.2023.1190833/full and the parallel inverter P-f/Q-V model at https://link.springer.com/article/10.1186/s41601-022-00248-9.

## Limits

- The network is one common aggregate bus. There is no AC phasor network, feeder impedance, line loss, power-angle or electromagnetic transient model.
- The frequency equation is a reduced aggregate swing balance, not detailed VSG rotor, PLL, inner-loop, or DC-link dynamics.
- Generator active/reactive power limits clip droop commands. A generator at its limit is named in the summary.
- Protection is an instant trip when frequency or voltage leaves its range; after it every output is zero. There is no delay, ride-through curve, load shedding, or reconnection.
- Parameters and example disturbances are synthetic. There is no hardware, EMT-tool, or measured microgrid comparison.
- The outputs illustrate primary droop sharing and transient trends only; they are not grid-code, protection, stability-certification, or dispatch results.
