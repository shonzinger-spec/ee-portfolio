# Test plan

- Matched 50-ohm port produces zero reflected wave.
- 100-ohm load produces positive real Γ=1/3 for the declared current orientation.
- Narrowband analytic signal test recovers a known complex reflection ratio.
- Adaptive sample times resample uniformly; non-monotonic times and malformed vectors fail safely.
- Threshold intervals group finite and unbounded VSWR exceedances.
- Low-energy windows are masked and valid windows remain finite.
- Run ngspice transient example, parse wrdata, inspect CSV/JSON/SVG and run the isolated sign mutant.
