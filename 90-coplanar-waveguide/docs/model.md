# Model and assumptions

The model uses dimensionless conformal-map moduli for the air-side finite-ground geometry and the conductor-backed dielectric geometry. Complete elliptic integrals `K(k)` are evaluated with the arithmetic-geometric mean (AGM), and ratios `K(k)/K(k')` are formed with the complementary modulus `k'=sqrt(1-k²)`. The impedance/effective-permittivity mapping and finite-ground correction follow the cited grounded-CPW formulations.

For finite coplanar ground width `Gp`, the air-side modulus starts from `k∞=W/(W+2G)` and applies `k0=k∞ sqrt((1-k2²)/(1-k∞² k2²))`, where `k2=(W+2G)/(W+2G+2Gp)`. The backed modulus is `k3=tanh(πW/(4H))/tanh(π(W+2G)/(4H))`. Let `q0=K(k0)/K(k0')`, `q3=K(k3)/K(k3')`, and `d=t/G`. The first-order sidewall term is added as `d`; then `εeff=(q0+εr q3+d)/(q0+q3+d)` and `Z0=(η0/2)/[(q0+q3+d)sqrt(εeff)]`.

Inverse sizing uses bisection over an explicit interval. It assumes the requested target is bracketed and the response is monotonic within that interval. The library rejects invalid/non-finite inputs. Results do not model dispersion, dielectric or conductor loss, roughness, solder mask, detailed copper trapezoids, via/stitch inductance, connector launches, or a 3-D full-wave field solution. The finite-ground expression is a wide-ground approximation; the top and bottom grounds are treated as equipotential through stitching. The thickness term is only a first-order correction and was within 2.5% of the field solution up to a thickness of three quarters of the gap.

## Field solution

`cpw/field.py` solves for the electric potential on the cross-section by finite differences, on a grid that is finest at the metal edges. The trace is at 1 V and all grounds at 0 V. Solving once with the board and once with air gives capacitances `C` and `C0`, and `Z0 = 1/(c sqrt(C C0))`, `εeff = C/C0`. Metal boundaries stand eight board heights above and four to the side, or more for wide lines. For flat strips in air, where an exact answer exists, it reads 0.4% low. The summary warns when the formula differs from it by more than 4%.

References:

- [Ghione and Naldi, “Coplanar Waveguides for MMIC Applications: Effect of Upper Shielding, Conductor Backing, Finite-Extent Ground Planes, and Line-to-Line Coupling,” IEEE Transactions on Microwave Theory and Techniques, 1987](https://doi.org/10.1109/TMTT.1987.1133637).
- [AAVICO grounded CPW calculator and equations](https://www.aavico.com/academy/toolkits/coplanar-waveguide).
- [IndieRF grounded CPW tool and finite-ground/sidewall terms](https://www.indierf.com/tools/gcpw).
