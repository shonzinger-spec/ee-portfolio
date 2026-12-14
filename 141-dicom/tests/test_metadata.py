"""Hand-checked tests for the default-deny metadata scrubber."""

from __future__ import annotations

import copy

import pytest

from dicom_sim.metadata import (
    MetadataValidationError,
    PHILeakError,
    TAG_ACTIONS,
    anonymize_metadata,
    derive_patient_pseudonym,
    find_phi_leaks,
    make_tag,
    remaining_phi_strings,
    sensitive_terms,
    validate_metadata,
)

KEY = b"unit-test pseudonym key 16b"


def technical_tag(value="CT"):
    return {"group": "0008", "element": "0060", "vr": "CS", "value": value}


def identity_metadata():
    return {
        "(0008,0060)": technical_tag("CT"),
        "(0010,0010)": make_tag("0010", "0010", "PN", "PHANTOM^ALICE"),
        "(0010,0020)": make_tag("0010", "0020", "LO", "PATIENT-CT-01"),
        "(0010,0030)": make_tag("0010", "0030", "DA", "20300102"),
        "(0011,1001)": make_tag("0011", "1001", "ST", "PHANTOM^ALICE private note"),
    }


def test_tag_shape_and_validation_accepts_valid_nested_values():
    assert make_tag("0010", "0020", "LO", "ID") == {
        "group": "0010", "element": "0020", "vr": "LO", "value": "ID"
    }
    metadata = {"(0020,4000)": make_tag("0020", "4000", "ST", {
        "lines": ["alpha", "beta"], "frame": 3, "weight": 1.5,
    })}
    assert validate_metadata(metadata)["(0020,4000)"]["value"]["frame"] == 3


def test_metadata_validation_rejects_bad_keys_vrs_values_and_mismatches():
    bad_tags = ("00100010", "(0010,0020 ", "(0010,0020)", "(10,0020)", "(GGGG,EEEE)")
    for tag in bad_tags:
        with pytest.raises(MetadataValidationError):
            validate_metadata({tag: make_tag("0010", "0010", "PN", "X")})
    with pytest.raises(MetadataValidationError):
        validate_metadata({"(0010,0010)": make_tag("0010", "0020", "PN", "X")})
    for vr in ("lower", "ABC", "P N", "1"):
        with pytest.raises(MetadataValidationError):
            validate_metadata({"(0010,0010)": make_tag("0010", "0010", vr, "X")})
    for value in (float("nan"), float("inf"), None, {"x": b"bytes"}):
        with pytest.raises(MetadataValidationError):
            validate_metadata({"(0010,0010)": make_tag("0010", "0010", "LO", value)})
    with pytest.raises(MetadataValidationError):
        validate_metadata([make_tag("0010", "0010", "PN", "X")])


def test_patient_pseudonym_known_answer_repeat_and_key_separation():
    key = b"141-dicom public demonstration key"
    expected = "SIM-F58C8DDE5927D1A65DCE"
    actual = derive_patient_pseudonym("PATIENT-CT-01", key)
    assert actual == expected
    assert actual == derive_patient_pseudonym("PATIENT-CT-01", key)
    assert len(actual) == 24 and actual.startswith("SIM-")
    assert derive_patient_pseudonym("PATIENT-MRI-01", key) != actual
    assert derive_patient_pseudonym("PATIENT-CT-01", b"another demonstration key") != actual


def test_patient_pseudonym_rejects_bad_patient_or_key():
    for patient_id, key in (
        ("", KEY), (None, KEY), ("PATIENT", b"short"), ("PATIENT", "not-bytes"),
    ):
        with pytest.raises(ValueError):
            derive_patient_pseudonym(patient_id, key)


def test_anonymize_removes_unlisted_tags_and_replaces_identity_values():
    result = anonymize_metadata(identity_metadata(), KEY)
    assert set(result.metadata) == {"(0008,0060)", "(0010,0010)", "(0010,0020)"}
    assert "(0010,0030)" in result.removed_tags
    assert "(0011,1001)" in result.removed_tags
    assert result.metadata["(0010,0010)"]["value"] == "ANONYMOUS"
    assert result.metadata["(0010,0020)"]["value"] == derive_patient_pseudonym(
        "PATIENT-CT-01", KEY)
    assert result.metadata["(0008,0060)"]["value"] == "CT"
    assert result.retained_technical_tags == ("(0008,0060)",)


def test_anonymize_reports_private_removal_empty_and_missing_patient():
    private = identity_metadata()
    private["(7FE1,1001)"] = make_tag("7FE1", "1001", "UN", "private payload")
    private_result = anonymize_metadata(private, KEY)
    assert {"UNKNOWN_OR_PRIVATE_TAGS_REMOVED",
            "IDENTITY_OR_UNLISTED_TAGS_REMOVED"}.issubset(private_result.status_flags)
    empty = anonymize_metadata({}, KEY)
    assert empty.metadata == {}
    assert empty.status_flags == frozenset({"EMPTY_METADATA"})
    missing = anonymize_metadata({"(0008,0060)": technical_tag()}, KEY)
    assert "PATIENT_ID_MISSING" in missing.status_flags
    assert missing.metadata["(0008,0060)"]["value"] == "CT"


def test_phi_in_retained_technical_value_fails_closed():
    metadata = identity_metadata()
    metadata["(0008,0060)"] = technical_tag("PHANTOM^ALICE")
    with pytest.raises(PHILeakError):
        anonymize_metadata(metadata, KEY)


def test_phi_in_removed_nested_tag_does_not_leak_and_detector_walks_all_text():
    metadata = identity_metadata()
    metadata["(0029,1101)"] = make_tag("0029", "1101", "SQ", {
        "comment": ["street: 999 SYNTHETIC AVENUE", "name: PHANTOM^ALICE"],
    })
    result = anonymize_metadata(metadata, KEY)
    assert "(0029,1101)" in result.removed_tags
    assert remaining_phi_strings(metadata, result.metadata) == []
    assert find_phi_leaks(
        {"x": {"nested": ["PHANTOM^ALICE"], "note: PHANTOM^ALICE": 1}}, "ALICE",
    ) == ["alice"]
    assert find_phi_leaks({"x": {"value": "report for phantom^alice"}},
                          ["PHANTOM^ALICE"]) == ["phantom^alice"]


def test_sensitive_terms_collect_full_and_component_strings():
    terms = sensitive_terms(identity_metadata())
    assert {"phantom^alice", "phantom", "patient-ct-01", "20300102"}.issubset(terms)


def test_remaining_phi_strings_reports_sorted_unique_leaks():
    original = {"(0010,0010)": make_tag("0010", "0010", "PN", "PHANTOM^ALICE")}
    output = {"(0008,0060)": technical_tag("PHANTOM^ALICE REPORT")}
    assert remaining_phi_strings(original, output) == [
        "alice", "phantom", "phantom^alice"
    ]


def test_anonymize_does_not_mutate_source_and_deep_copies_output():
    metadata = identity_metadata()
    metadata["(0008,0018)"] = make_tag("0008", "0018", "UI", "2.25.1")
    frozen = copy.deepcopy(metadata)
    result = anonymize_metadata(metadata, KEY)
    assert metadata == frozen
    assert list(result.metadata) == sorted(result.metadata)
    result.metadata["(0008,0060)"]["value"] = "changed"
    assert metadata["(0008,0060)"]["value"] == "CT"


def test_action_table_is_default_deny_and_phi_terms_input_is_validated():
    assert TAG_ACTIONS["(0010,0010)"] == "replace_patient_name"
    assert TAG_ACTIONS["(0010,0020)"] == "pseudonymize_patient_id"
    assert TAG_ACTIONS.get("(0010,2155)") is None
    with pytest.raises(ValueError):
        find_phi_leaks({}, [123])
