"""Active finding codes (SPECIFICATION.md Appendix C)."""

from types import MappingProxyType

from repoaudit.models import SECRET_PATTERN_IDS, Archetype, RuleSpec
from repoaudit.rules.catalog import RULES

_RULE_SUFFIXES = {
    "DOC-002": ("too-short",),
    "DOC-005": ("too-short", "truncated"),
    "STR-001": ("no-patterns", "truncated"),
    "STR-003": ("no-rules", "truncated"),
    "STR-004": ("large-file", "no-subject", "truncated"),
    "STR-005": (
        "reserved-character",
        "reserved-name",
        "trailing-character",
        "case-collision",
        "no-subject",
        "truncated",
    ),
    "STR-006": ("cluttered", "no-subject"),
    "TST-002": ("low-ratio",),
    "CI-003": ("unpinned-action", "truncated"),
    "CI-004": ("pipe-to-shell", "truncated"),
    "SEC-002": (*SECRET_PATTERN_IDS, "no-subject", "truncated"),
    "SEC-003": ("sensitive-file", "no-subject", "truncated"),
    "SEC-004": ("truncated",),
    "MNT-005": ("long-file", "no-subject", "truncated"),
}


def _codes(spec: RuleSpec) -> tuple[str, ...]:
    suffixes = list(_RULE_SUFFIXES.get(spec.id, ()))
    if spec.archetype is Archetype.PRESENCE and spec.id != "DOC-002":
        suffixes.append("missing")
    if spec.prerequisite is not None:
        suffixes.append("prerequisite")
    return tuple(f"{spec.id}.{suffix}" for suffix in sorted(suffixes))


FINDING_CODES = MappingProxyType({spec.id: _codes(spec) for spec in RULES})
