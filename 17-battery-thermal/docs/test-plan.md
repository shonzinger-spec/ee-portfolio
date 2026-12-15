# Acceptance checks

- Positive current lowers SOC at the specified Ah rate; negative current raises SOC.
- Discharge voltage falls below OCV and charge voltage rises above OCV at the initial instant.
- Resistive heating raises cell temperature above ambient under sustained load.
- An intentionally elevated-temperature abuse profile raises reaction fraction, remains bounded, and can cross the configured thermal flag, at which point integration stops at the crossing.
- SOC boundary crossings are flagged while voltage remains finite.
- Invalid inputs and nonphysical parameters are rejected.
- The documented command runs deterministically and writes CSV and plot artifacts.
- Opus review status is explicitly pending and names independent review targets.
