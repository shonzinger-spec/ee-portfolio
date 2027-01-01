# Model notes

## Discretization and loads

The busway is a 1D length coordinate. The default setup has 121 nodes over 60 m at 0.5 m spacing and runs for 24 h in 5 s explicit steps, after one unrecorded day that warms it up. Loads, ambient temperature and airflow repeat every day. Rack taps are unevenly spaced at 5 m intervals with deterministic nonuniform nominal kW and a synthetic daytime/batch profile. For a one-ended feed, each segment's current is the sum of downstream three-phase rack power divided by `sqrt(3) V_LL PF`; upstream segments therefore carry more current.

The local heat source is three-phase `q' = 3 I² ρ(T)/A`, with `ρ(T)=ρ20[1+α(T−20°C)]`. Effective copper thermal capacitance and axial conductance sum the three phase bars. The explicit update includes axial Fourier conduction and convection `hP(Tambient−T)`. Both ends have zero axial heat flux (insulated Neumann boundary). Ambient temperature and airflow vary over the day and along the busway. The convection correlation `h = 5 + 8√v` and enclosure perimeter are assumptions, not site measurements.

Two effects are available but off by default. `ac_resistance_ratio` multiplies the resistance, to stand for uneven AC current in thick bars. `emissivity` adds radiation to surroundings at ambient temperature. `output/sensitivity.csv` shows how much each could change the peak.

The explicit stability guard checks the combined diffusion and convection number against 0.5. It rejects unsafe time/space grids before simulation.

## Copper property basis

The reference values are `ρ20 = 1.724×10⁻⁸ Ω·m`, `α = 0.00393 /°C`, `k = 400 W/(m·K)`, density 8960 kg/m³, and specific heat 385 J/(kg·K). Copper properties depend on grade and temperature; these are nominal illustrative constants. The NIST materials circular describes the 20°C standard copper resistivity and linear temperature correction; the Copper Development Association lists representative room-temperature thermal conductivity and specific heat. References: [NIST Circular 447](https://nvlpubs.nist.gov/nistpubs/Legacy/circ/nbscircular447.pdf#page=18), [Copper Development Association material properties](https://www.copper.org/publications/pub_list/pdf/7014.pdf).

## Interpretation limits

This model omits busway enclosure thermal mass, joints, contact resistance, calculated skin and proximity effects, phase imbalance, nonlinear airflow, rack-level heat exchange, temperature-dependent material properties beyond resistivity, and validated manufacturer geometry. The 90.18°C peak in the default synthetic run must not be compared directly with an equipment rating or code limit. The output is a solver demonstration, not an ampacity or safety evaluation.
