"""Strict scrubbing of a from-scratch, DICOM-shaped tag dictionary.

This is not a DICOM file parser and not a production de-identification profile.
It is a default-deny teaching model: only the explicitly retained technical
attributes and three explicitly replaced identity attributes can survive.
Unknown and private tags are removed, including comments and nested text.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
import hashlib
import hmac
import math
import re
from typing import Iterator

TAG_PATTERN = re.compile(r"^\([0-9A-F]{4},[0-9A-F]{4}\)$")
VR_PATTERN = re.compile(r"^[A-Z]{2}$")
PSEUDONYM_CONTEXT = b"141-dicom/patient-id/v1\x00"

# Actions are the project's small PS3.15-basic-shaped checklist, not a claim to
# implement that standard.  Everything absent from this mapping is removed.
TAG_ACTIONS = {
    "(0010,0010)": "replace_patient_name",
    "(0010,0020)": "pseudonymize_patient_id",
    "(0008,0080)": "replace_institution",
    "(0008,0060)": "keep",  # Modality
    "(0018,0050)": "keep",  # SliceThickness, mm
    "(0018,0060)": "keep",  # KVP
    "(0018,0080)": "keep",  # RepetitionTime, ms
    "(0018,0081)": "keep",  # EchoTime, ms
    "(0018,0087)": "keep",  # MagneticFieldStrength, tesla
    "(0028,0002)": "keep",  # SamplesPerPixel
    "(0028,0004)": "keep",  # PhotometricInterpretation
    "(0028,0010)": "keep",  # Rows
    "(0028,0011)": "keep",  # Columns
    "(0028,0030)": "keep",  # PixelSpacing, mm
    "(0028,0100)": "keep",  # BitsAllocated
    "(0028,1050)": "keep",  # WindowCenter
    "(0028,1051)": "keep",  # WindowWidth
    "(0028,1052)": "keep",  # RescaleIntercept
    "(0028,1053)": "keep",  # RescaleSlope
}


class MetadataValidationError(ValueError):
    """The input does not follow the documented tag-dictionary shape."""


class PHILeakError(RuntimeError):
    """A sensitive source string survived the default-deny transformation."""


@dataclass(frozen=True)
class AnonymizationResult:
    metadata: dict
    removed_tags: tuple[str, ...]
    replaced_tags: tuple[str, ...]
    retained_technical_tags: tuple[str, ...]
    status_flags: frozenset[str]


def make_tag(group: str, element: str, vr: str, value: object) -> dict:
    """Construct one entry; useful to callers creating synthetic fixtures."""

    return {"group": group, "element": element, "vr": vr, "value": value}


def _validate_value(value: object, path: str) -> None:
    if isinstance(value, str) or isinstance(value, (bool, int)):
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise MetadataValidationError(f"{path} contains a non-finite number")
        return
    if isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            _validate_value(item, f"{path}[{index}]")
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise MetadataValidationError(f"{path} has a non-string nested key")
            _validate_value(item, f"{path}.{key}")
        return
    raise MetadataValidationError(f"{path} has unsupported value type {type(value).__name__}")


def validate_metadata(metadata: object) -> dict:
    """Validate ``(gggg,eeee) -> {group, element, vr, value}`` recursively."""

    if not isinstance(metadata, dict):
        raise MetadataValidationError("metadata must be a dictionary")
    for tag, entry in metadata.items():
        if not isinstance(tag, str) or not TAG_PATTERN.fullmatch(tag):
            raise MetadataValidationError(f"invalid uppercase DICOM-shaped tag key: {tag!r}")
        if not isinstance(entry, dict) or set(entry) != {"group", "element", "vr", "value"}:
            raise MetadataValidationError(
                f"{tag} entry must contain exactly group, element, vr, value"
            )
        group, element, vr = entry["group"], entry["element"], entry["vr"]
        if not isinstance(group, str) or not isinstance(element, str):
            raise MetadataValidationError(f"{tag} group and element must be strings")
        if tag != f"({group},{element})":
            raise MetadataValidationError(f"{tag} key does not match its group/element fields")
        if not isinstance(vr, str) or not VR_PATTERN.fullmatch(vr):
            raise MetadataValidationError(f"{tag} VR must be two uppercase letters")
        _validate_value(entry["value"], f"{tag}.value")
    return metadata


def _walk_strings(value: object, *, include_keys: bool = True) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, item in value.items():
            if include_keys and isinstance(key, str):
                yield key
            yield from _walk_strings(item, include_keys=include_keys)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _walk_strings(item, include_keys=include_keys)


def sensitive_terms(metadata: dict) -> frozenset[str]:
    """Collect source strings from every removed/replaced tag.

    Full strings and alphanumeric components of at least four characters are
    included.  This is a regression scanner for known fixture PHI, not a
    semantic identifier detector.  Default-deny removal is the primary guard.
    """

    validate_metadata(metadata)
    terms: set[str] = set()
    for tag, entry in metadata.items():
        if TAG_ACTIONS.get(tag) == "keep":
            continue
        for text in _walk_strings(entry["value"], include_keys=True):
            stripped = text.strip()
            if len(stripped) >= 4:
                terms.add(stripped.casefold())
            for component in re.findall(r"[A-Za-z0-9]{4,}", stripped):
                terms.add(component.casefold())
    return frozenset(terms)


def find_phi_leaks(metadata: dict, phi_terms: object) -> list[str]:
    """Deep-search dictionary keys, values, lists, and nested dictionaries."""

    if isinstance(phi_terms, str):
        terms = {phi_terms}
    else:
        try:
            terms = set(phi_terms)  # type: ignore[arg-type]
        except TypeError as exc:
            raise ValueError("phi_terms must be a string or an iterable of strings") from exc
    if any(not isinstance(term, str) for term in terms):
        raise ValueError("phi_terms must contain only strings")
    clean_terms = {
        term.strip().casefold()
        for term in terms
        if term.strip()
    }
    hits: set[str] = set()
    for output_text in _walk_strings(metadata, include_keys=True):
        folded = output_text.casefold()
        for term in clean_terms:
            if term in folded:
                hits.add(term)
    return sorted(hits)


def remaining_phi_strings(original_metadata: dict, output_metadata: dict) -> list[str]:
    """Return source PHI terms that remain anywhere in the output dictionary."""

    return find_phi_leaks(output_metadata, sensitive_terms(original_metadata))


def derive_patient_pseudonym(patient_id: str, pseudonym_key: bytes) -> str:
    """Return SIM-<20 hex> = HMAC-SHA256(key, context || patient_id)[0:20].

    The keyed digest deliberately supports deterministic linkage in this demo.
    It is not encryption, and the hard-coded key used by main.py is public.
    """

    if not isinstance(patient_id, str) or not patient_id:
        raise ValueError("patient_id must be a non-empty string")
    if not isinstance(pseudonym_key, bytes) or len(pseudonym_key) < 16:
        raise ValueError("pseudonym_key must be bytes of at least 16 bytes")
    message = PSEUDONYM_CONTEXT + patient_id.encode("utf-8")
    digest = hmac.new(pseudonym_key, message, hashlib.sha256).hexdigest().upper()
    return "SIM-" + digest[:20]


def anonymize_metadata(metadata: dict, pseudonym_key: bytes) -> AnonymizationResult:
    """Remove/replace identity data and reject any detected post-scrub leak.

    The input is never mutated.  Empty metadata is handled explicitly with an
    ``EMPTY_METADATA`` status.  Missing PatientID is also flagged, never filled
    from another field.  An unsafe retained value raises ``PHILeakError``.
    """

    original = validate_metadata(metadata)
    if not isinstance(pseudonym_key, bytes) or len(pseudonym_key) < 16:
        raise ValueError("pseudonym_key must be bytes of at least 16 bytes")
    if not original:
        return AnonymizationResult({}, (), (), (), frozenset({"EMPTY_METADATA"}))

    output: dict = {}
    removed: list[str] = []
    replaced: list[str] = []
    retained: list[str] = []
    flags: set[str] = set()
    for tag in sorted(original):
        entry = original[tag]
        action = TAG_ACTIONS.get(tag, "remove")
        if action == "remove":
            removed.append(tag)
            if tag not in {
                "(0008,0018)", "(0008,0020)", "(0008,0050)", "(0008,0080)",
                "(0008,0090)", "(0010,0010)", "(0010,0020)", "(0010,0030)",
                "(0010,0040)", "(0010,1000)", "(0010,1040)", "(0020,000D)",
                "(0020,000E)", "(0020,4000)",
            }:
                flags.add("UNKNOWN_OR_PRIVATE_TAGS_REMOVED")
            continue
        new_entry = copy.deepcopy(entry)
        if action == "replace_patient_name":
            new_entry["value"] = "ANONYMOUS"
            replaced.append(tag)
        elif action == "replace_institution":
            new_entry["value"] = "ANONYMOUS_SITE"
            replaced.append(tag)
        elif action == "pseudonymize_patient_id":
            new_entry["value"] = derive_patient_pseudonym(entry["value"], pseudonym_key)
            replaced.append(tag)
        elif action == "keep":
            retained.append(tag)
        else:  # Defensive: an edited action table must fail closed.
            raise MetadataValidationError(f"unknown action {action!r} for {tag}")
        output[tag] = new_entry

    if "(0010,0020)" not in original:
        flags.add("PATIENT_ID_MISSING")
    if removed:
        flags.add("IDENTITY_OR_UNLISTED_TAGS_REMOVED")
    leaks = remaining_phi_strings(original, output)
    if leaks:
        raise PHILeakError("sensitive source strings survived: " + ", ".join(leaks))
    return AnonymizationResult(
        metadata=output,
        removed_tags=tuple(removed),
        replaced_tags=tuple(replaced),
        retained_technical_tags=tuple(retained),
        status_flags=frozenset(flags),
    )
