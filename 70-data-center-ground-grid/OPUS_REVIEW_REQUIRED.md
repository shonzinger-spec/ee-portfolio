# Opus review required — Prompt 70

Status: **pending independent review; not independently verified**.

This prompt concerns electrical shock safety. Please treat the implementation as an educational prototype and review with particular skepticism:

- Verify the 50 kg/70 kg tolerable touch/step equations, Cs factor, Sverak equation, units, fault-duration handling, current split, decrement factor, and GPR arithmetic against IEEE Std 80 and its applicable corrigenda.
- Challenge the layered-soil depth-weighted reduction, treatment of rods, uniform current-per-length electrode model, surface-potential kernel, scalar GPR touch estimate, and 1 m step map. These are disclosed simplifications, not IEEE-compliant numerical methods.
- Re-run `python3 -m unittest discover -s tests -v`, `sh tests/negative_gate.sh`, and `python3 -m groundgrid --out output`; verify outputs in `docs/verification.log`.
- Confirm the standard's current status/edition and local applicability directly with IEEE and relevant authorities.
- Ensure no output is framed as a safe design, a compliance determination, a certified apparent resistance, or installation advice. A real design needs complete site measurements, return-path/system analysis, field validation, and qualified engineering review.

Do not mark independently verified until all equations and model limitations have been checked. This tool must not be used to approve or build a grounding grid.
