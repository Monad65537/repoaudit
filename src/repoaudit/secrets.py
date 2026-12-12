"""Detection of potential secrets (SPECIFICATION.md Section 10).

Only the pattern identifier and the 1-based line number of a match are kept. Matched bytes
are never stored, returned, logged or placed in an exception: the matcher works with match
offsets, and the only content-dependent decision (the AWS ``EXAMPLE`` allowlist) compares
bytes in place.

Every pattern is a ``bytes`` expression with bounded quantifiers and no nested quantifiers;
look-behinds and look-aheads have a fixed width of one byte. The work per match attempt is
therefore bounded by the longest quantifier (1,000 bytes for the PyPI pattern), and the
total work is linear in the input size.
"""

import re
from dataclasses import dataclass
from typing import Final

from repoaudit.models import SECRET_PATTERN_IDS, Encoding, SecretHit


@dataclass(frozen=True, slots=True)
class SecretPattern:
    """A detection pattern. ``description`` is fixed report text."""

    id: str
    description: str
    expression: re.Pattern[bytes]

    def __repr__(self) -> str:
        return f"SecretPattern({self.id!r})"


def _pattern(pattern_id: str, description: str, expression: bytes) -> SecretPattern:
    return SecretPattern(pattern_id, description, re.compile(expression))


PATTERNS: Final[tuple[SecretPattern, ...]] = (
    _pattern(
        "aws-access-key-id",
        "AWS access key ID",
        rb"(?<![A-Z0-9])(?:AKIA|ASIA|ABIA|ACCA)[A-Z0-9]{16}(?![A-Z0-9])",
    ),
    _pattern(
        "github-token",
        "GitHub classic or app token",
        rb"(?<![A-Za-z0-9_])gh[pousr]_[A-Za-z0-9]{36,251}(?![A-Za-z0-9_])",
    ),
    _pattern(
        "github-fine-grained-token",
        "GitHub fine-grained token",
        rb"(?<![A-Za-z0-9_])github_pat_[A-Za-z0-9_]{80,251}(?![A-Za-z0-9_])",
    ),
    _pattern(
        "gitlab-token",
        "GitLab personal access token",
        rb"(?<![A-Za-z0-9_])glpat-[A-Za-z0-9_-]{20,251}(?![A-Za-z0-9_-])",
    ),
    _pattern(
        "slack-token",
        "Slack token",
        rb"(?<![A-Za-z0-9])xox[abposr]-[A-Za-z0-9-]{10,251}",
    ),
    _pattern(
        "slack-webhook",
        "Slack incoming webhook URL",
        rb"https://hooks\.slack\.com/services/T[A-Z0-9]{8,12}/B[A-Z0-9]{8,12}/[A-Za-z0-9]{20,32}",
    ),
    _pattern(
        "stripe-live-key",
        "Stripe live secret or restricted key",
        rb"(?<![A-Za-z0-9])(?:sk|rk)_live_[A-Za-z0-9]{20,251}",
    ),
    _pattern(
        "google-api-key",
        "Google API key",
        rb"(?<![A-Za-z0-9_-])AIza[0-9A-Za-z_-]{35}(?![A-Za-z0-9_-])",
    ),
    _pattern(
        "npm-token",
        "npm access token",
        rb"(?<![A-Za-z0-9_])npm_[A-Za-z0-9]{36}(?![A-Za-z0-9_])",
    ),
    _pattern(
        "pypi-token",
        "PyPI API token",
        rb"pypi-AgEIcHlwaS5vcmc[A-Za-z0-9_-]{50,1000}",
    ),
    _pattern(
        "anthropic-api-key",
        "Anthropic API key",
        rb"(?<![A-Za-z0-9_-])sk-ant-[A-Za-z0-9_-]{32,251}",
    ),
    _pattern(
        "openai-api-key",
        "OpenAI project or service key",
        rb"(?<![A-Za-z0-9_-])sk-(?:proj|svcacct|admin)-[A-Za-z0-9_-]{20,251}",
    ),
    _pattern(
        "private-key-block",
        "PEM/OpenSSH/PGP private key header",
        rb"-----BEGIN (?:RSA |DSA |EC |OPENSSH |ENCRYPTED |PGP )?PRIVATE KEY(?: BLOCK)?-----",
    ),
)

if tuple(pattern.id for pattern in PATTERNS) != SECRET_PATTERN_IDS:  # pragma: no cover
    raise RuntimeError("the secret pattern table does not match SECRET_PATTERN_IDS")

PATTERNS_BY_ID: Final = {pattern.id: pattern for pattern in PATTERNS}
_AWS_INDEX: Final = SECRET_PATTERN_IDS.index("aws-access-key-id")
_ALLOWLIST_SUFFIX: Final = b"EXAMPLE"


@dataclass(frozen=True, slots=True)
class SecretScan:
    """Located hits (at most the per-file cap) and the total number of matches."""

    hits: tuple[SecretHit, ...]
    total: int


def scannable_bytes(data: bytes, encoding: Encoding) -> bytes:
    """The bytes the patterns are applied to: UTF-16 text is re-encoded as UTF-8; all
    other text (including unsupported encodings) is matched as read."""
    if encoding is not Encoding.UTF_16:
        return data
    try:
        return data.decode("utf-16").encode("utf-8")
    except UnicodeDecodeError:
        # Decoder exceptions carry the original bytes. The reader only labels valid UTF-16.
        pass
    raise ValueError("secret scanning requires valid UTF-16 for this encoding")


def scan(data: bytes, encoding: Encoding, *, max_hits: int) -> SecretScan:
    """Find potential secrets in the content of one text file.

    Hits are ordered by line, then by pattern order, then by position; only the first
    ``max_hits`` are located, but every match is counted.
    """
    if type(data) is not bytes:
        raise TypeError("data must be bytes")
    if not isinstance(encoding, Encoding):
        raise TypeError("encoding must be an Encoding")
    if type(max_hits) is not int or max_hits < 1:
        raise ValueError("max_hits must be a positive int")
    target = scannable_bytes(data, encoding)
    located: list[tuple[int, int]] = []
    total = 0
    for index, pattern in enumerate(PATTERNS):
        line, position, kept = 1, 0, 0
        for match in pattern.expression.finditer(target):
            if index == _AWS_INDEX and target.endswith(_ALLOWLIST_SUFFIX, *match.span()):
                continue
            total += 1
            # No later hit of this pattern can precede its first max_hits hits.
            if kept < max_hits:
                start = match.start()
                line += target.count(b"\n", position, start)
                position = start
                located.append((line, index))
                kept += 1
    located.sort()
    hits = tuple(
        SecretHit(SECRET_PATTERN_IDS[index], number) for number, index in located[:max_hits]
    )
    return SecretScan(hits=hits, total=total)
