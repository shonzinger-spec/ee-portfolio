"""Negative gate: main.py's checks must fail when a safeguard is broken.

Each mutant disables exactly one safeguard - the default-deny metadata
allowlist, the keyed PatientID pseudonym, the separable Gaussian path, the
boundary convention, the Gaussian DC normalization, or the Sobel operator -
and runs the full check list.  A mutant is caught only when at least one
check FAILs.  A crash is reported separately and does not count as caught:
it shows the mutant broke the code, not that a check noticed the error.

The mutants deliberately stay inside validation windows where a smaller
change would stay silent; the reason is stated on each function.

    python3 tools/negative_gate.py
"""

from __future__ import annotations

import contextlib
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import main  # noqa: E402
from dicom_sim import image_ops, metadata  # noqa: E402


@contextlib.contextmanager
def patched(target, name, value):
    original = getattr(target, name)
    setattr(target, name, value)
    try:
        yield original
    finally:
        setattr(target, name, original)


@contextlib.contextmanager
def combined(*contexts):
    with contextlib.ExitStack() as stack:
        for context in contexts:
            stack.enter_context(context)
        yield


def phi_allowlist_disabled():
    """Identity tags are marked keep instead of removed/replaced.

    A01 fails because its required-removed set survives.  The leak scanner is
    not patched, but the source identity strings are no longer classified as
    sensitive once their tags are allowlisted, so this mutant isolates the
    allowlist decision rather than the deep-search safeguard.
    """
    allow_all = dict(metadata.TAG_ACTIONS)
    for tag in ("(0010,0010)", "(0010,0020)", "(0010,0030)",
                "(0011,1001)", "(0020,4000)"):
        allow_all[tag] = "keep"
    return patched(metadata, "TAG_ACTIONS", allow_all)


def pseudonym_replaced_by_constant():
    """PatientID becomes a fixed non-PHI string instead of the keyed HMAC.

    A02 fails on the known answer and key-separation assertions.  A mutant
    returning the raw PatientID would crash in PHILeakError, which is a
    broken run rather than evidence that a check caught the weakened
    pseudonym; the constant avoids that crash.
    """
    def constant_pseudonym(patient_id, pseudonym_key):
        del patient_id, pseudonym_key
        return "SIM-000000000000000000"

    return combined(
        patched(metadata, "derive_patient_pseudonym", constant_pseudonym),
        patched(main, "derive_patient_pseudonym", constant_pseudonym),
    )


def gaussian_column_pass_removed():
    """Separable blur becomes row-only: the column convolution is skipped.

    G03 fails because the outer-product 2-D reference no longer matches.
    A subtle wrong order (columns then rows) would be mathematically
    identical for a symmetric Gaussian and cannot be caught by any check;
    the honest way to attack separability is to remove one pass.
    """
    def rows_only(pixel_intensity, row_kernel, column_kernel, boundary_mode="reflect"):
        del column_kernel
        return image_ops.convolve2d(pixel_intensity, row_kernel[None, :], boundary_mode)

    return patched(image_ops, "separable_convolve", rows_only)


def boundary_mode_forced_to_replicate():
    """Every requested boundary mode silently becomes replicate.

    G04's hand-padded reflect and zero cases fail.  Forgetting one mode in
    the accepted set would raise a validation error (a crash path), so this
    mutant attacks the convention itself while leaving validation armed.
    """
    original_pad = image_ops.pad_image

    def always_replicate(pixel_intensity, radius_y, radius_x, boundary_mode="reflect"):
        return original_pad(pixel_intensity, radius_y, radius_x, "replicate")

    return combined(
        patched(image_ops, "pad_image", always_replicate),
        patched(main, "pad_image", always_replicate),
    )


def gaussian_normalization_removed():
    """Raw sampled Gaussian weights are used without dividing by their sum.

    G01 fails because the sigma-1.25 kernel sum is far above 1.  A 1e-12
    perturbation would stay inside G01's 2e-15 window and also inside the
    separability identity, so the mutant removes the normalization entirely.
    """
    return patched(image_ops, "_normalise_weights", lambda weights: weights)


def sobel_y_operator_zeroed():
    """The vertical Sobel kernel is replaced by zeros.

    S01 fails on the rotated step's Gy and direction.  Scaling Sobel by 1.01
    would stay inside the analytic equality? No - it would fail; the zero
    kernel is used because it cleanly removes one operator rather than
    introducing a tolerance-sensitive scale.
    """
    return patched(
        image_ops, "SOBEL_Y_CONVOLUTION_KERNEL",
        image_ops.SOBEL_Y_CONVOLUTION_KERNEL * 0.0,
    )


MUTANTS = (
    ("M1", "metadata allowlist opened to identity tags", phi_allowlist_disabled),
    ("M2", "pseudonym replaced by a constant non-keyed ID", pseudonym_replaced_by_constant),
    ("M3", "Gaussian column convolution pass removed", gaussian_column_pass_removed),
    ("M4", "boundary mode forced to replicate", boundary_mode_forced_to_replicate),
    ("M5", "Gaussian DC normalization removed", gaussian_normalization_removed),
    ("M6", "vertical Sobel operator zeroed", sobel_y_operator_zeroed),
)


def run_mutant(make_patch):
    buffer = io.StringIO()
    try:
        with make_patch(), contextlib.redirect_stdout(buffer):
            results = main.run_checks(make_plots=False, print_header=False)
    except Exception as exc:  # noqa: BLE001 - a crash IS a result here
        return None, f"{type(exc).__name__}: {exc}"
    return [check_id for check_id, passed in results if not passed], None


def main_gate() -> int:
    print("DICOM spatial filter + PHI scrubber 141 - negative gate "
          "(each mutant breaks one safeguard)")
    baseline, crash = run_mutant(contextlib.nullcontext)
    if crash:
        print(f"baseline: CRASHED {crash}")
        return 1
    if baseline:
        print(f"baseline: FAILING {', '.join(baseline)}")
        return 1
    print("baseline: all checks pass")
    caught = 0
    for mutant_id, description, make_patch in MUTANTS:
        failed, crash = run_mutant(make_patch)
        if crash:
            print(f"  {mutant_id:<3s} {description:<48s} {'CRASHED':<10s} {crash}")
            continue
        verdict = "caught" if failed else "NOT CAUGHT"
        caught += bool(failed)
        print(f"  {mutant_id:<3s} {description:<48s} {verdict:<10s} "
              f"failing: {', '.join(failed) if failed else '-'}")
    print(f"\n{caught}/{len(MUTANTS)} mutants caught")
    return 0 if caught == len(MUTANTS) else 1


if __name__ == "__main__":
    sys.exit(main_gate())
