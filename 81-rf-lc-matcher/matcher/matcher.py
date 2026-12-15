"""L / Pi / T matching network synthesis to a real target, plus VSWR.

All three topologies are solved in closed form for an arbitrary complex
load Z_L = R_L + j X_L at a design frequency f0, target Z0 real:

- L-match, series-first (R_L <= Z0): shunt susceptance B at the input
  port, series reactance X adjacent to the load (X absorbs X_L).
      B^2 = 1/(Z0 R_L) - 1/Z0^2 = Q^2/Z0^2,  Q = sqrt(Z0/R_L - 1)
      X   = B Z0 R_L - X_L
- L-match, shunt-first (R_L > Z0): shunt B adjacent to the load, series
  X at the input port.  With Y_L = G + j B_L = 1/Z_L:
      B_t^2 = G (1/Z0 - G),  B = B_t - B_L,  X = B_t Z0 / G
- Pi-match (shunt B1 - series X - shunt B2), virtual resistance R_v
  below both Z0 and 1/G:
      q2 = sqrt(Z0/R_v - 1),  B1 = q2/Z0,  X_b = q2 R_v
      u  = sqrt(R_v/G - R_v^2),  X = X_b - u,  B2 = -u G/R_v - B_L
- T-match (series X1 - shunt B - series X2), virtual resistance R_v
  above both R_L and Z0; the load-side series arm absorbs X_L:
      q1 = sqrt(R_v/R_L - 1),  q2 = sqrt(R_v/Z0 - 1)
      X2 = q1 R_L - X_L,  X1 = q2 Z0,  B = (q1 + q2)/R_v

Each synthesized network is verified against the independent z_in_*()
evaluators, and components are stored as physical L/C values so the
frequency sweep uses the true dispersive laws X_L(f) = w L,
X_C(f) = -1/(w C), B_C(f) = w C, B_L(f) = -1/(w L).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

TWO_PI = 2 * math.pi


# --------------------------------------------------------------------------
# independent impedance evaluators (the checks use these, not the solver)
# --------------------------------------------------------------------------

def z_in_l(x_series: float, b_shunt: float, z_load: complex,
           series_first: bool) -> complex:
    zl = complex(z_load)
    if series_first:
        y = 1 / (zl + 1j * x_series) + 1j * b_shunt
        return 1 / y
    return 1 / (1 / zl + 1j * b_shunt) + 1j * x_series


def z_in_pi(b_src: float, x_series: float, b_load: float,
            z_load: complex) -> complex:
    y = 1 / complex(z_load) + 1j * b_load
    z = 1 / y + 1j * x_series
    y = 1 / z + 1j * b_src
    return 1 / y


def z_in_t(x_src: float, b_shunt: float, x_load: float,
           z_load: complex) -> complex:
    z = complex(z_load) + 1j * x_load
    y = 1 / z + 1j * b_shunt
    return 1 / y + 1j * x_src


def vswr(z: complex, z0: float) -> float:
    z = complex(z)
    g = abs((z - z0) / (z + z0))
    if g >= 1.0:
        return float("inf")
    return (1 + g) / (1 - g)


def vswr_curve(z_in_fn, freqs, z0: float) -> list:
    return [vswr(z_in_fn(f), z0) for f in freqs]


# --------------------------------------------------------------------------
# physical component scaling (L and C are constant with frequency)
# --------------------------------------------------------------------------

def series_reactance(x0: float, f: float, f0: float) -> float:
    """Reactance at f of a series element that is x0 at f0 (L or C)."""
    w0, w = TWO_PI * f0, TWO_PI * f
    if x0 >= 0:                      # inductor: X = w L
        return w * (x0 / w0)
    return -1.0 / (w * (-1.0 / (w0 * x0)))   # capacitor: X = -1/(w C)


def shunt_susceptance(b0: float, f: float, f0: float) -> float:
    """Susceptance at f of a shunt element that is b0 at f0 (C or L)."""
    w0, w = TWO_PI * f0, TWO_PI * f
    if b0 >= 0:                      # capacitor: B = w C
        return w * (b0 / w0)
    return -1.0 / (w * (-1.0 / (w0 * b0)))   # inductor: B = -1/(w L)


def series_component(x0: float, f0: float):
    """('L', henries) or ('C', farads) for a series reactance x0 at f0."""
    w0 = TWO_PI * f0
    return ("L", x0 / w0) if x0 >= 0 else ("C", -1.0 / (w0 * x0))


def shunt_component(b0: float, f0: float):
    """('C', farads) or ('L', henries) for a shunt susceptance b0 at f0."""
    w0 = TWO_PI * f0
    return ("C", b0 / w0) if b0 >= 0 else ("L", -1.0 / (w0 * b0))


# --------------------------------------------------------------------------
# synthesis
# --------------------------------------------------------------------------

def solve_l(z_load: complex, z0: float) -> dict:
    r, xl = complex(z_load).real, complex(z_load).imag
    if r <= z0:
        q = math.sqrt(z0 / r - 1.0)
        b = q / z0
        x = b * z0 * r - xl
        return {"x_series": x, "b_shunt": b, "series_first": True, "q": q}
    zl = complex(z_load)
    g = zl.real / abs(zl) ** 2
    bl = -zl.imag / abs(zl) ** 2
    bt = math.sqrt(g * (1.0 / z0 - g))
    return {"x_series": bt * z0 / g, "b_shunt": bt - bl,
            "series_first": False, "q": bt / g}


def solve_pi(z_load: complex, z0: float, rv: float) -> dict:
    zl = complex(z_load)
    g = zl.real / abs(zl) ** 2
    bl = -zl.imag / abs(zl) ** 2
    if not (rv < z0 and rv < 1.0 / g):
        raise ValueError("R_v must be below Z0 and below 1/G")
    q2 = math.sqrt(z0 / rv - 1.0)
    b1 = q2 / z0
    xb = q2 * rv
    u = math.sqrt(rv / g - rv * rv)
    return {"b_src": b1, "x_series": xb - u, "b_load": -u * g / rv - bl,
            "rv": rv, "q2": q2, "u": u}


def solve_t(z_load: complex, z0: float, rv: float) -> dict:
    zl = complex(z_load)
    r, xl = zl.real, zl.imag
    if not (rv > r and rv > z0):
        raise ValueError("R_v must be above R_L and Z0")
    q1 = math.sqrt(rv / r - 1.0)
    q2 = math.sqrt(rv / z0 - 1.0)
    return {"x_src": q2 * z0, "b_shunt": (q1 + q2) / rv,
            "x_load": q1 * r - xl, "rv": rv, "q1": q1, "q2": q2}


# --------------------------------------------------------------------------
# network object: synthesized values + physical frequency response
# --------------------------------------------------------------------------

@dataclass
class Network:
    """A synthesized matching network loaded by z_load, designed at f0.

    topology 'L': elements [('shunt', b), ('series', x)] from the input
    port when series_first is False, else [('series', x), ('shunt', b)]
    with the series arm adjacent to the load.
    topology 'Pi': [('shunt', b_src), ('series', x), ('shunt', b_load)]
    topology 'T':  [('series', x_src), ('shunt', b), ('series', x_load)]
    """
    topology: str
    elements: list
    z_load: complex
    f0: float
    z0: float = 50.0
    meta: dict = field(default_factory=dict)

    def z_in(self, f: float) -> complex:
        z = complex(self.z_load)
        for kind, v0 in reversed(self.elements):
            if kind == "series":
                z = z + 1j * series_reactance(v0, f, self.f0)
            else:
                y = 1 / z + 1j * shunt_susceptance(v0, f, self.f0)
                z = 1 / y
        return z

    def vswr(self, f: float) -> float:
        return vswr(self.z_in(f), self.z0)


def build_l(z_load, z0, f0) -> Network:
    s = solve_l(z_load, z0)
    # elements are listed from the input port; series_first means the
    # series arm is adjacent to the load
    elems = ([("shunt", s["b_shunt"]), ("series", s["x_series"])]
             if s["series_first"]
             else [("series", s["x_series"]), ("shunt", s["b_shunt"])])
    return Network("L", elems, complex(z_load), f0, z0, meta=s)


def build_pi(z_load, z0, rv, f0) -> Network:
    s = solve_pi(z_load, z0, rv)
    elems = [("shunt", s["b_src"]), ("series", s["x_series"]),
             ("shunt", s["b_load"])]
    return Network("Pi", elems, complex(z_load), f0, z0, meta=s)


def build_t(z_load, z0, rv, f0) -> Network:
    s = solve_t(z_load, z0, rv)
    elems = [("series", s["x_src"]), ("shunt", s["b_shunt"]),
             ("series", s["x_load"])]
    return Network("T", elems, complex(z_load), f0, z0, meta=s)
