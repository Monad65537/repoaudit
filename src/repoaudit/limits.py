"""Resource limits (SPECIFICATION.md Section 5.7)."""

from dataclasses import dataclass, fields
from typing import Final


@dataclass(frozen=True, slots=True, kw_only=True)
class ScanLimits:
    """Bounds on traversal, reading and report sizes.

    The defaults are the documented limits of RepoAudit 0.1.0. They are not configurable from
    the command line; tests may construct smaller limits.
    """

    max_depth: int = 32
    max_entries: int = 50_000
    max_directory_entries: int = 10_000
    max_file_bytes: int = 2_097_152
    max_total_read_bytes: int = 67_108_864
    binary_sniff_bytes: int = 8_192
    max_secret_hits_per_file: int = 100
    max_findings_per_rule: int = 50
    max_evidence_items: int = 20
    max_listed_skips: int = 500
    large_file_bytes: int = 10_485_760
    max_source_lines: int = 1_000

    def __post_init__(self) -> None:
        for field in fields(self):
            value = getattr(self, field.name)
            if type(value) is not int:
                raise TypeError(f"{field.name} must be an int, not {type(value).__name__}")
            if value <= 0:
                raise ValueError(f"{field.name} must be greater than zero")
        if not self.binary_sniff_bytes <= self.max_file_bytes <= self.max_total_read_bytes:
            raise ValueError(
                "limits must satisfy binary_sniff_bytes <= max_file_bytes <= max_total_read_bytes"
            )
        if self.max_directory_entries > self.max_entries:
            raise ValueError("max_directory_entries must not exceed max_entries")


DEFAULT_LIMITS: Final = ScanLimits()
