# Model and engineering limits

## Voltages

The sending end is fed by a 500 kV AC bus through a transformer. The disturbance moves phases B and C towards phase A by the same angle `d`. This lowers the usable (positive sequence) voltage to `(1 + 2 cos d)/3` and adds a negative sequence part. Each end has two six-pulse bridges in series:

`Vd = 2 · (1.35 V cos(angle) − (3/π) X I)`

`V` is the usable line voltage at the converter, `X` the commutation reactance and `I` the DC current. The angle is the firing angle at the sending end and the extinction angle at the receiving end. The DC line follows `L dI/dt = Vsend − Vreceive − R I`. Power is voltage times current: kV · kA = MW.

An unbalanced supply also causes a ripple at twice the line frequency. Its size, `2 · 1.35 · V2`, and the current it drives through the reactor are reported, but not simulated.

## Control

- The **current order** is the requested power divided by the filtered DC voltage. It is limited to `max_current_ka`, and lowered further when the DC voltage falls below `low_voltage_limit` of normal.
- The **sending end** controls the current to this order with its firing angle.
- The **receiving end** normally runs at its smallest extinction angle. When the current falls more than `current_margin` below the order, it raises the angle, which lowers its voltage, and holds the current there.

Both are PI controllers whose integral stays within the angle limits. The simulation starts in balance, calculated from the equations above.

The firing table idealizes twelve events per cycle from the final firing angle. It is not a valve-level waveform.

## Checks

The tests compare average voltage and ripple with the waveform of an ideal bridge, both settled states with hand calculations, and the line current with its equation. A ten times smaller time step changes the results by less than 1%.

## Limits

- Commutation failure, valve faults, harmonics, filters, transformers' own behavior and DC faults are omitted.
- Both AC networks are ideal. Short-circuit ratio, synchronization and tap changers are not modeled.
- In a real unbalanced supply, overlap differs from valve to valve. Here it is the same for all.
- Ratings, reactances and controller settings are illustrative. The results establish no stability, equipment capability, or grid-code compliance.

IEEE and CIGRE materials describe broader planning and converter-system concerns. This project uses them as references only.
