"""Run-time construction of synthetic sensitive values.

The repository must never contain literal strings that match RepoAudit's secret patterns
(AGENTS.md), so every value is assembled from fragments when a test runs. None of these
values is a real credential.
"""


def aws_access_key_id() -> str:
    """A string with the shape of an AWS access key ID."""
    return "AK" + "IA" + "Q" * 8 + "ZZZZ" + "7777"


def private_key_block() -> str:
    """A string with the shape of a PEM private-key block (no valid key material)."""
    dashes = "-" * 5
    return (
        f"{dashes}BEGIN {'PRIVATE'} KEY{dashes}\n"
        + "MIIB" + "x" * 60 + "\n"
        + f"{dashes}END {'PRIVATE'} KEY{dashes}\n"
    )  # fmt: skip


def sentinel(label: str) -> bytes:
    """Distinctive bytes used to prove that content outside the root is never returned."""
    return ("REPOAUDIT-" + "SENTINEL-" + label.upper() + "-" + "0123456789abcdef" * 2).encode()


def _run(alphabet: str, length: int) -> str:
    return (alphabet * (length // len(alphabet) + 1))[:length]


_ALNUM = "Ab3Cd4Ef5Gh6"
_UPPER = "Q7R8S9T0"


def pattern_example(pattern_id: str) -> str:
    """A run-time synthesized value matching the named pattern of SPECIFICATION.md
    Section 10. Prefixes are split so that this module contains no matching literal."""
    examples = {
        "aws-access-key-id": lambda: aws_access_key_id(),
        "github-token": lambda: "gh" + "p_" + _run(_ALNUM, 36),
        "github-fine-grained-token": lambda: "github" + "_pat_" + _run(_ALNUM + "_", 82),
        "gitlab-token": lambda: "gl" + "pat-" + _run(_ALNUM + "-", 20),
        "slack-token": lambda: "xo" + "xb-" + _run("1234567890-", 24),
        "slack-webhook": lambda: (
            "https://hooks"
            + ".slack.com/services/"
            + "T"
            + _run(_UPPER, 9)
            + "/B"
            + _run(_UPPER, 9)
            + "/"
            + _run(_ALNUM, 24)
        ),
        "stripe-live-key": lambda: "sk" + "_live_" + _run(_ALNUM, 24),
        "google-api-key": lambda: "AI" + "za" + _run(_ALNUM + "_-", 35),
        "npm-token": lambda: "np" + "m_" + _run(_ALNUM, 36),
        "pypi-token": lambda: "pypi-" + "AgEIcHlwaS5vcmc" + _run(_ALNUM, 60),
        "anthropic-api-key": lambda: "sk-" + "ant-" + _run(_ALNUM + "_-", 40),
        "openai-api-key": lambda: "sk-" + "proj-" + _run(_ALNUM, 30),
        "private-key-block": lambda: private_key_block().splitlines()[0],
    }
    return examples[pattern_id]()
