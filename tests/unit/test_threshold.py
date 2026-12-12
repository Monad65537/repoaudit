"""Tests for threshold parsing and comparison (T-THR-001)."""

import pytest

from repoaudit.errors import ErrorCode, InputError
from repoaudit.threshold import parse_threshold, threshold_met

pytestmark = pytest.mark.trace("T-THR-001")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("0", 0.0),
        ("000", 0.0),
        ("7", 7.0),
        ("007", 7.0),
        ("72.5", 72.5),
        ("99.999999", 99.999999),
        ("100", 100.0),
        ("100.0", 100.0),
        ("100.000000", 100.0),
        ("0.000001", 0.000001),
    ],
)
def test_valid_thresholds(text: str, expected: float) -> None:
    assert parse_threshold(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "",
        " ",
        "nan",
        "NaN",
        "inf",
        "-inf",
        "Infinity",
        "-1",
        "-0",
        "+50",
        "1e2",
        "1E1",
        "100.1",
        "100.000001",
        "101",
        "999",
        "1000",
        "0100",
        "72.",
        ".5",
        "72.1234567",
        "7_0",
        "50 ",
        " 50",
        "50\n",
        "5,5",
        "abc",
        "0x10",
        "\u0661\u0660",  # ARABIC-INDIC DIGITS ONE ZERO, accepted by float()
        "\uff15\uff10",  # FULLWIDTH DIGITS FIVE ZERO, accepted by float()
    ],
)
def test_invalid_thresholds(text: str) -> None:
    with pytest.raises(InputError) as caught:
        parse_threshold(text)
    assert caught.value.code is ErrorCode.INVALID_THRESHOLD


def test_invalid_threshold_message_does_not_echo_user_text() -> None:
    with pytest.raises(InputError) as caught:
        parse_threshold("5\x1b[31m")
    assert "\x1b" not in caught.value.message
    assert "[31m" not in caught.value.message


def test_parse_threshold_requires_a_string() -> None:
    with pytest.raises(TypeError):
        parse_threshold(50)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("score", "threshold", "expected"),
    [
        (0, 0.0, True),
        (0, 0.000001, False),
        (50, 50.0, True),
        (50, 50.000001, False),
        (72, 72.5, False),
        (73, 72.5, True),
        (99, 99.999999, False),
        (100, 100.0, True),
        (100, 0.0, True),
        (0, 100.0, False),
    ],
)
def test_threshold_comparison_boundaries(score: int, threshold: float, expected: bool) -> None:
    assert threshold_met(score, threshold) is expected


@pytest.mark.parametrize(
    ("score", "threshold", "error"),
    [
        (50.0, 50.0, TypeError),
        (True, 50.0, TypeError),
        (-1, 50.0, ValueError),
        (101, 50.0, ValueError),
        (50, float("nan"), ValueError),
        (50, float("inf"), ValueError),
        (50, -0.5, ValueError),
        (50, 100.5, ValueError),
        (50, "50", TypeError),
    ],
)
def test_threshold_comparison_rejects_invalid_inputs(
    score: object, threshold: object, error: type
) -> None:
    with pytest.raises(error):
        threshold_met(score, threshold)  # type: ignore[arg-type]
