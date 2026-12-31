# Acceptance checks

- The default run settles within 10 V of 1 kV.
- Load drop and ripple match the published formulas at 12.5, 25 and 50 kHz.
- With no load the output reaches the ideal stage sum; one stage doubles the peak.
- Energy from the supply equals energy delivered, stored and lost within 1.5%.
- The start-up surge and bus sag agree with the source resistance.
- Heavier load lowers output and bus voltage. A short run reports that it has not settled.
- The saved waveform shows the full secondary swing. Halving the time step changes the output by less than 0.2%.
- Invalid settings and unsuitable time steps are refused.
- `tools/negative_gate.py` breaks nineteen rules one at a time; a test must fail for each.
