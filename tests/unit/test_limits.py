"""Tests for resource-limit configuration (T-LIM-001)."""

import dataclasses

import pytest

from repoaudit.limits import DEFAULT_LIMITS, ScanLimits

# SPECIFICATION.md Section 5.7, restated literally.
EXPECTED_DEFAULTS = {
    "max_depth": 32,
    "max_entries": 50_000,
    "max_directory_entries": 10_000,
    "max_file_bytes": 2 * 1024 * 1024,
    "max_total_read_bytes": 64 * 1024 * 1024,
    "binary_sniff_bytes": 8_192,
    "max_secret_hits_per_file": 100,
    "max_findings_per_rule": 50,
    "max_evidence_items": 20,
    "max_listed_skips": 500,
    "large_file_bytes": 10 * 1024 * 1024,
    "max_source_lines": 1_000,
}

pytestmark = pytest.mark.trace("T-LIM-001")


def test_defaults_equal_the_specified_literals() -> None:
    assert dataclasses.asdict(DEFAULT_LIMITS) == EXPECTED_DEFAULTS
    assert ScanLimits() == DEFAULT_LIMITS


def test_limits_are_immutable_and_keyword_only() -> None:
    with pytest.raises(dataclasses.FrozenInstanceError):
        DEFAULT_LIMITS.max_depth = 1  # type: ignore[misc]
    with pytest.raises(TypeError):
        ScanLimits(32)  # type: ignore[misc]


def test_small_consistent_limits_are_accepted() -> None:
    limits = ScanLimits(
        max_depth=1,
        max_entries=1,
        max_directory_entries=1,
        max_file_bytes=1,
        max_total_read_bytes=1,
        binary_sniff_bytes=1,
        max_secret_hits_per_file=1,
        max_findings_per_rule=1,
        max_evidence_items=1,
        max_listed_skips=1,
        large_file_bytes=1,
        max_source_lines=1,
    )
    assert limits.max_depth == 1


@pytest.mark.parametrize("field", list(EXPECTED_DEFAULTS))
@pytest.mark.parametrize("value", [0, -1])
def test_non_positive_values_are_rejected(field: str, value: int) -> None:
    with pytest.raises(ValueError, match=field):
        ScanLimits(**{field: value})


@pytest.mark.parametrize("field", list(EXPECTED_DEFAULTS))
@pytest.mark.parametrize("value", [True, 1.0, "1", None])
def test_non_integer_values_are_rejected(field: str, value: object) -> None:
    with pytest.raises(TypeError, match=field):
        ScanLimits(**{field: value})  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "overrides",
    [
        {"binary_sniff_bytes": 4_096, "max_file_bytes": 2_048},
        {"max_file_bytes": 4_096, "max_total_read_bytes": 2_048},
        {"max_directory_entries": 101, "max_entries": 100},
    ],
)
def test_inconsistent_limits_are_rejected(overrides: dict[str, int]) -> None:
    with pytest.raises(ValueError, match=r"binary_sniff_bytes|max_directory_entries"):
        ScanLimits(**overrides)


def test_boundary_equal_values_are_consistent() -> None:
    limits = ScanLimits(
        binary_sniff_bytes=100,
        max_file_bytes=100,
        max_total_read_bytes=100,
        max_directory_entries=7,
        max_entries=7,
    )
    assert limits.max_file_bytes == limits.max_total_read_bytes == 100
