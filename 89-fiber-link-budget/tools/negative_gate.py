"""Negative gate: main.py's checks must fail when any one safeguard breaks.

Each mutant patches exactly one model safeguard - the splice/connector
loss in the span budget, the EDFA noise figure in the ASE power, the
OSNR cascade sum, the erfc argument in the BER model, the chromatic
dispersion accumulation, the PMD quadrature law, the margin sign in the
budget, or the dispersion penalty - and re-runs the full check list.
A mutant is CAUGHT only if at least one check FAILs; a crash is reported
separately and does not count.

    python3 tools/negative_gate.py
"""

from __future__ import annotations

import contextlib
import io
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import main  # noqa: E402
import fiber_link.ber as ber_mod  # noqa: E402
import fiber_link.edfa as edfa_mod  # noqa: E402
import fiber_link.fiber as fiber_mod  # noqa: E402
import fiber_link.link as link_mod  # noqa: E402


@contextlib.contextmanager
def patched(target, name, value):
    original = getattr(target, name)
    setattr(target, name, value)
    try:
        yield original
    finally:
        setattr(target, name, original)


def splice_loss_dropped():
    """Span loss counts fiber only, no splices/connectors: F01 fails."""
    real = fiber_mod.Span.loss_db

    def no_splices(self):
        return self.alpha_db_km * self.length_km

    return patched(fiber_mod.Span, "loss_db", no_splices)


def noise_figure_ignored():
    """n_sp forced to 1 (NF ignored): ASE too low, OSNR too high - O01
    fails against the analytic value."""
    return patched(edfa_mod.EDFA, "n_sp", property(lambda self: 1.0))


def osnr_cascade_min_instead_of_sum():
    """Cascaded OSNR taken as the best span instead of the harmonic sum
    (noise powers adding): O01/O02 fail."""
    real_result = link_mod.Link.result

    def min_cascade(self):
        r = real_result(self)
        r.osnr_db = r.span_osnr_db[0]          # min == per-span here
        r.osnr_eff_db = r.osnr_db - r.disp_penalty_db
        return r

    return patched(link_mod.Link, "result", min_cascade)


def ber_erfc_sign_flipped():
    """BER = 0.5*erfc(-Q/sqrt(2)) ~ 1 everywhere: B01/B02 fail."""
    return patched(ber_mod, "ber_from_q",
                   lambda q: 0.5 * math.erfc(-q / math.sqrt(2.0)))


def dispersion_not_accumulated():
    """CD uses D per span without multiplying by length: C01/C02 fail."""
    real = fiber_mod.Span.chromatic_dispersion_ps_nm

    def no_length(self):
        return self.dispersion_ps_nm_km

    return patched(fiber_mod.Span, "chromatic_dispersion_ps_nm", no_length)


def pmd_linear_instead_of_sqrt():
    """PMD = D_pmd * L instead of D_pmd * sqrt(L): P01 fails."""
    real = fiber_mod.Span.pmd_ps

    def linear(self):
        return self.pmd_ps_sqrt_km * self.length_km

    return patched(fiber_mod.Span, "pmd_ps", linear)


def margin_sign_flipped():
    """margin = sensitivity - rx instead of rx - penalty - sensitivity:
    F02 fails."""
    real_result = link_mod.Link.result

    def flipped(self):
        r = real_result(self)
        r.margin_db = -r.margin_db
        return r

    return patched(link_mod.Link, "result", flipped)


def dispersion_penalty_ignored():
    """Penalty forced to 0 in the result: C02's penalty clause and the
    margin checks fail."""
    real_result = link_mod.Link.result

    def no_penalty(self):
        r = real_result(self)
        r.disp_penalty_db = 0.0
        r.margin_db = r.rx_power_dbm - r.sensitivity_dbm
        r.osnr_eff_db = r.osnr_db
        return r

    return patched(link_mod.Link, "result", no_penalty)


MUTANTS = [
    ("M1", "splice/connector loss dropped", splice_loss_dropped),
    ("M2", "EDFA noise figure ignored", noise_figure_ignored),
    ("M3", "OSNR cascade = min, not noise sum", osnr_cascade_min_instead_of_sum),
    ("M4", "BER erfc sign flipped", ber_erfc_sign_flipped),
    ("M5", "chromatic dispersion not accumulated", dispersion_not_accumulated),
    ("M6", "PMD linear instead of sqrt", pmd_linear_instead_of_sqrt),
    ("M7", "budget margin sign flipped", margin_sign_flipped),
    ("M8", "dispersion penalty ignored", dispersion_penalty_ignored),
]


def run_mutant(make_patch):
    buffer = io.StringIO()
    try:
        with make_patch(), contextlib.redirect_stdout(buffer):
            results, _metrics, _ok = main.run_checks(make_plots=False)
    except Exception as exc:  # noqa: BLE001 - a crash IS a result here
        return None, f"{type(exc).__name__}: {exc}"
    return [cid for cid, ok in results if not ok], None


def main_gate():
    print("Fiber dispersion link budget 89 - negative gate (each mutant "
          "breaks one safeguard)")
    baseline, crash = run_mutant(contextlib.nullcontext)
    if crash or baseline:
        print(f"baseline: {'crashed: ' + crash if crash else 'FAILING '
              + ', '.join(baseline)}")
        return 1
    print("baseline: all checks pass")
    caught = 0
    for mutant_id, description, make_patch in MUTANTS:
        failed, crash = run_mutant(make_patch)
        if crash:
            print(f"  {mutant_id:<4s} {description:<40s} {'CRASHED':<11s} "
                  f"{crash}")
            continue
        verdict = "caught" if failed else "NOT CAUGHT"
        caught += bool(failed)
        print(f"  {mutant_id:<4s} {description:<40s} {verdict:<11s} "
              f"failing: {', '.join(failed) if failed else '-'}")
    print(f"\n{caught}/{len(MUTANTS)} mutants caught")
    return 0 if caught == len(MUTANTS) else 1


if __name__ == "__main__":
    sys.exit(main_gate())
