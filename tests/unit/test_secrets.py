"""Secret detection (SPECIFICATION.md Section 10). All synthetic values are assembled at run
time by ``helpers.secrets_factory``; none is a real credential."""

import pickle
import re
import time
from pathlib import Path

import pytest

from helpers.secrets_factory import aws_access_key_id, pattern_example
from repoaudit import secrets
from repoaudit.models import SECRET_PATTERN_IDS, Encoding, SecretHit

ROOT = Path(__file__).resolve().parents[2]


def scan(
    text: str | bytes, encoding: Encoding = Encoding.UTF_8, max_hits: int = 100
) -> secrets.SecretScan:
    data = text.encode("utf-8") if isinstance(text, str) else text
    return secrets.scan(data, encoding, max_hits=max_hits)


def ids(text: str | bytes) -> list[str]:
    return [hit.pattern_id for hit in scan(text).hits]


def test_pattern_table_matches_the_specification() -> None:
    """The compiled expressions are exactly those of the Section 10 table, in order."""
    spec = (ROOT / "SPECIFICATION.md").read_text(encoding="utf-8")
    section = spec[spec.index("## 10. Secret Detection") : spec.index("## 11. Security")]
    rows = [line for line in section.splitlines() if line.startswith("| `") and "|---" not in line]
    parsed = []
    for row in rows:
        cells = [cell.strip() for cell in re.split(r"(?<!\\)\|", row)[1:-1]]
        parsed.append((cells[0].strip("`"), cells[2].strip("`").replace("\\|", "|")))
    assert [pattern_id for pattern_id, _ in parsed] == list(SECRET_PATTERN_IDS)
    for (pattern_id, expression), pattern in zip(parsed, secrets.PATTERNS, strict=True):
        assert pattern.id == pattern_id
        assert pattern.expression.pattern == expression.encode()


@pytest.mark.trace("T-SEC-001")
@pytest.mark.parametrize("pattern_id", SECRET_PATTERN_IDS)
def test_each_pattern_detects_a_synthesized_example(pattern_id: str) -> None:
    value = pattern_example(pattern_id)
    assert ids(f"token = {value}\n") == [pattern_id]
    assert ids(value) == [pattern_id]  # at the start and the end of the data


@pytest.mark.trace("T-SEC-002")
@pytest.mark.parametrize(
    "text",
    [
        "AK" + "IA" + "Q" * 15,  # too short
        "AK" + "IB" + "Q" * 16,  # wrong prefix
        "X" + "AK" + "IA" + "Q" * 16,  # embedded: preceded by an identifier character
        "AK" + "IA" + "Q" * 17,  # embedded: followed by an identifier character
        "ak" + "ia" + "q" * 16,  # patterns are case-sensitive
        "gh" + "p_" + "a" * 35,
        "gh" + "x_" + "a" * 36,
        "my_" + "gh" + "p_" + "a" * 36,
        "gh" + "p_" + "a" * 36 + "_x",
        "github" + "_pat_" + "a" * 79,
        "gl" + "pat-" + "a" * 19,
        "xo" + "xz-" + "a" * 20,
        "axo" + "xb-" + "a" * 20,
        "sk" + "_test_" + "a" * 24,
        "sk" + "_live_" + "a" * 19,
        "AI" + "za" + "a" * 34,
        "AI" + "za" + "a" * 36,
        "np" + "m_" + "a" * 35,
        "pypi-" + "AgEIcHlwaS5vcmc" + "a" * 49,
        "sk-" + "ant-" + "a" * 31,
        "sk-" + "a" * 40,
        "sk-" + "user-" + "a" * 30,
        "-" * 5 + "BEGIN PUBLIC KEY" + "-" * 5,
        "-" * 5 + "BEGIN CERTIFICATE" + "-" * 5,
        "-" * 5 + "BEGIN RSA PRIVATE KEY" + "-" * 4,
        "",
    ],
)
def test_near_misses_do_not_match(text: str) -> None:
    assert ids(text) == []


@pytest.mark.trace("T-SEC-004")
def test_aws_example_placeholders_are_allowlisted() -> None:
    placeholder = "AK" + "IA" + "IOSFODNN7" + "EXAMPLE"
    assert ids(placeholder) == []
    assert ids(f"{placeholder}\n{aws_access_key_id()}\n") == ["aws-access-key-id"]
    assert scan(placeholder).total == 0


@pytest.mark.trace("T-SEC-005")
@pytest.mark.parametrize(
    "unit",
    [
        "A",
        "AK" + "IA",
        "gh" + "p_" + "a" * 300,
        "github" + "_pat_" + "a" * 300 + " ",
        "xo" + "xb-",
        "AI" + "za",
        "pypi-" + "AgEIcHlwaS5vcmc",
        "sk-" + "ant-" + "-" * 40,
        "-" * 5 + "BEGIN ",
        " " * 64,
        "\n",
    ],
)
def test_pathological_inputs_are_linear(unit: str) -> None:
    data = (unit * (2 * 1024 * 1024 // len(unit) + 1)).encode()[: 2 * 1024 * 1024]
    started = time.perf_counter()
    found = secrets.scan(data, Encoding.UTF_8, max_hits=100)
    assert time.perf_counter() - started < 20.0  # generous: linear patterns take ~1 s
    assert len(found.hits) <= 100


@pytest.mark.trace("T-SEC-005", "T-SEC-006")
def test_dense_matches_are_counted_but_only_capped_hits_are_located() -> None:
    key = aws_access_key_id().encode() + b"\n"
    repetitions = 2 * 1024 * 1024 // len(key)
    started = time.perf_counter()
    found = scan(key * repetitions, max_hits=3)
    assert time.perf_counter() - started < 20.0
    assert found.total == repetitions
    assert [(hit.pattern_id, hit.line) for hit in found.hits] == [
        ("aws-access-key-id", i) for i in (1, 2, 3)
    ]


@pytest.mark.trace("T-SEC-006")
def test_mislabeled_utf16_cannot_expose_decoder_input() -> None:
    data = b"\xff\xfe" + (aws_access_key_id().encode() + b"\xff")
    with pytest.raises(ValueError, match="valid UTF-16") as caught:
        scan(data, Encoding.UTF_16)
    assert caught.value.__context__ is None
    assert caught.value.__cause__ is None
    assert type(caught.value) is ValueError


def test_patterns_have_no_nested_or_unbounded_quantifiers() -> None:
    """Static ReDoS review: every repeat is bounded and no repeat contains another."""
    from re import _parser  # type: ignore[attr-defined]

    def walk(items, inside_repeat: bool) -> None:
        for op, argument in items:
            name = str(op)
            if name in ("MAX_REPEAT", "MIN_REPEAT", "POSSESSIVE_REPEAT"):
                low, high, body = argument
                assert high != _parser.MAXREPEAT, "unbounded quantifier"
                assert not inside_repeat or (low == high == 1), "nested quantifier"
                walk(body, inside_repeat=True)
            elif name == "SUBPATTERN":
                walk(argument[-1], inside_repeat)
            elif name == "BRANCH":
                for branch in argument[1]:
                    walk(branch, inside_repeat)
            elif name in ("ASSERT", "ASSERT_NOT"):
                walk(argument[1], inside_repeat)

    for pattern in secrets.PATTERNS:
        walk(_parser.parse(pattern.expression.pattern.decode()), inside_repeat=False)


@pytest.mark.trace("T-SEC-006")
def test_line_numbers_are_one_based_and_ordered() -> None:
    key = aws_access_key_id()
    token = pattern_example("npm-token")
    text = f"{token}\nfirst\r\n\n{key} {token}\nlast {key}"
    found = scan(text)
    assert [(hit.line, hit.pattern_id) for hit in found.hits] == [
        (1, "npm-token"),
        (4, "aws-access-key-id"),
        (4, "npm-token"),
        (5, "aws-access-key-id"),
    ]
    assert found.total == 4


@pytest.mark.trace("T-SEC-006")
def test_per_file_cap_keeps_the_first_hits_and_counts_all() -> None:
    key = aws_access_key_id()
    found = scan("\n".join([key] * 7), max_hits=3)
    assert [hit.line for hit in found.hits] == [1, 2, 3]
    assert found.total == 7


@pytest.mark.trace("T-SEC-006")
def test_hits_store_no_value() -> None:
    value = pattern_example("github-token")
    found = scan(f"x = '{value}'\n")
    hit = found.hits[0]
    assert hit == SecretHit("github-token", 1)
    assert set(SecretHit.__slots__) == {"pattern_id", "line"}
    dumped = pickle.dumps(found).decode("latin-1")
    for text in (repr(hit), str(hit), repr(found), str(found), dumped):
        assert value not in text
        assert value[4:20] not in text


def test_multiple_patterns_on_one_line_and_multiline_key_block() -> None:
    from helpers.secrets_factory import private_key_block

    text = pattern_example("slack-webhook") + " " + pattern_example("stripe-live-key") + "\n"
    text += private_key_block()
    assert [(h.line, h.pattern_id) for h in scan(text).hits] == [
        (1, "slack-webhook"),
        (1, "stripe-live-key"),
        (2, "private-key-block"),
    ]


def test_long_lines_and_adjacent_matches() -> None:
    key = aws_access_key_id()
    text = "x" * 100_000 + " " + key + " " + key + " " + "y" * 100_000
    assert [(h.line, h.pattern_id) for h in scan(text).hits] == [(1, "aws-access-key-id")] * 2


def test_malformed_candidates_are_ignored() -> None:
    truncated = "-" * 5 + "BEGIN PRIVATE KEY"
    assert ids(truncated + "\n" + "sk" + "_live_" + "\x00" * 30) == []


@pytest.mark.parametrize(
    ("encoding", "data"),
    [
        (Encoding.UTF_16, ("a\n" + aws_access_key_id()).encode("utf-16")),
        (Encoding.UTF_8_SIG, ("a\n" + aws_access_key_id()).encode("utf-8-sig")),
        (Encoding.UNSUPPORTED, b"\xff\xfe\xfa\n" + aws_access_key_id().encode()),
    ],
)
def test_unusual_encodings_are_scanned(encoding: Encoding, data: bytes) -> None:
    assert [(h.line, h.pattern_id) for h in scan(data, encoding).hits] == [(2, "aws-access-key-id")]


@pytest.mark.parametrize(
    ("data", "encoding", "max_hits", "error"),
    [
        ("text", Encoding.UTF_8, 1, TypeError),
        (b"x", "utf-8", 1, TypeError),
        (b"x", Encoding.UTF_8, 0, ValueError),
        (b"x", Encoding.UTF_8, True, ValueError),
    ],
)
def test_invalid_arguments(data: object, encoding: object, max_hits: object, error: type) -> None:
    with pytest.raises(error):
        secrets.scan(data, encoding, max_hits=max_hits)  # type: ignore[arg-type]


def test_secret_hit_validation() -> None:
    with pytest.raises(ValueError, match="pattern"):
        SecretHit("password", 1)
    with pytest.raises(ValueError, match="line"):
        SecretHit("npm-token", 0)
    assert repr(secrets.PATTERNS[0]) == "SecretPattern('aws-access-key-id')"
