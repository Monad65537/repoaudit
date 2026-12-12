"""Security hygiene predicates and redacted rule evidence on synthetic repositories."""

from pathlib import Path

import pytest

from helpers.audit_helpers import (
    ABSENT,
    NO_SUBJECT,
    NO_VIOLATION,
    NOT_INSPECTABLE,
    PASS,
    PREREQ_FAILED,
    PREREQ_INCONCLUSIVE,
    VIOLATION,
    audit,
    located,
    reasons,
    result,
    verdict,
)
from helpers.repo_builder import Tree, build
from helpers.secrets_factory import aws_access_key_id, pattern_example
from repoaudit.limits import ScanLimits


@pytest.mark.trace("T-RUL-SEC-001")
@pytest.mark.parametrize(
    "tree",
    [
        {"SECURITY": "x"},
        {"DOCS": {"security.rst": "x"}},
        {".GitHub": {"Security.md": "x"}},
    ],
)
def test_security_policy_recognized_locations(tmp_path: Path, tree: Tree) -> None:
    outcome = audit(build(tmp_path / "repo", tree))
    assert verdict(outcome, "SEC-001") == PASS


@pytest.mark.trace("T-RUL-SEC-001")
def test_security_policy_size_and_listing_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Simulated link and unlisted directories with real file sizes."""
    root = build(tmp_path / "repo", {"SECURITY.md": "", "docs": {}, "src": {"SECURITY.md": "x"}})
    assert verdict(audit(root), "SEC-001") == ABSENT
    with monkeypatch.context() as faults:
        assert verdict(audit(root, faults, unlisted=["src"]), "SEC-001") == ABSENT
    for paths, issues in (
        ({"links": ["SECURITY.md"]}, ("link_not_followed",)),
        ({"unlisted": ["docs"]}, ("permission_denied",)),
    ):
        with monkeypatch.context() as faults:
            outcome = audit(root, faults, **paths)
        assert verdict(outcome, "SEC-001") == NOT_INSPECTABLE
        assert reasons(outcome, "SEC-001") == issues


@pytest.mark.trace("T-RUL-SEC-002")
def test_secrets_are_located_with_caps_and_take_precedence_over_unread_files(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Matches in UTF-16 and raw unsupported text with simulated denial of another read."""
    key = aws_access_key_id()
    token = pattern_example("npm-token")
    root = build(
        tmp_path / "repo",
        {
            "alpha": (f"text\n{token} {key}\n{key}\n").encode("utf-16"),
            "beta": b"\xff\n" + key.encode() + b"\n",
            "hidden": "x",
        },
    )
    outcome = audit(
        root,
        monkeypatch,
        unread=["hidden"],
        limits=ScanLimits(max_secret_hits_per_file=2, max_findings_per_rule=1),
    )
    assert verdict(outcome, "SEC-002") == VIOLATION
    assert located(outcome, "SEC-002") == [
        ("SEC-002.aws-access-key-id", "alpha", 2),
        ("SEC-002.truncated", None, None),
    ]
    row = result(outcome, "SEC-002")
    assert row.summary == "4 potential secret(s) found."
    assert row.findings[-1].message == "3 further occurrence(s) not listed."
    assert [(item.path.display(), item.code) for item in outcome.diagnostics] == [
        ("beta", "unsupported_encoding"),
    ]
    assert "\n" not in row.findings[0].message


@pytest.mark.trace("T-RUL-SEC-002")
def test_secrets_need_at_least_one_text_subject_and_complete_coverage(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Simulate listing and read denial, offline files and unfollowed links."""
    binary = b"\0" + aws_access_key_id().encode() * 6
    root = build(tmp_path / "repo", {"sample.bin": binary, "dir": {}})
    outcome = audit(root, limits=ScanLimits(max_file_bytes=30, binary_sniff_bytes=16))
    assert verdict(outcome, "SEC-002") == NO_SUBJECT
    assert outcome.scan_complete
    assert [skip.reason for skip in outcome.skips] == ["oversized_binary"]
    (root / "sample.txt").write_bytes(b"caf\xe9")
    assert verdict(audit(root), "SEC-002") == NO_VIOLATION
    for paths, expected in (
        ({"unlisted": ["dir"]}, "permission_denied"),
        ({"unread": ["sample.txt"]}, "permission_denied"),
        ({"offline": ["sample.txt"]}, "offline_file"),
    ):
        with monkeypatch.context() as faults:
            outcome = audit(root, faults, **paths)
        assert verdict(outcome, "SEC-002") == NOT_INSPECTABLE
        assert reasons(outcome, "SEC-002") == (expected,)
    with monkeypatch.context() as faults:
        assert verdict(audit(root, faults, links=["sample.txt"]), "SEC-002") == NO_SUBJECT


@pytest.mark.trace("T-RUL-SEC-003")
@pytest.mark.parametrize(
    "name",
    [
        ".env",
        ".env.dev",
        "a.pem",
        "a.key",
        "a.p12",
        "a.pfx",
        "a.jks",
        "a.keystore",
        "a.kdbx",
        "a.ppk",
        "a.tfstate",
        "a.tfstate.backup",
        "id_rsa",
        "id_dsa",
        "id_ecdsa",
        "id_ed25519",
        ".netrc",
        "_netrc",
        ".pypirc",
        ".htpasswd",
        ".git-credentials",
    ],
)
def test_sensitive_names_require_no_file_content(tmp_path: Path, name: str) -> None:
    outcome = audit(build(tmp_path / "repo", {"nested": {name.upper(): b"\0"}}))
    assert verdict(outcome, "SEC-003") == VIOLATION
    assert located(outcome, "SEC-003") == [
        ("SEC-003.sensitive-file", f"nested/{name.upper()}", None)
    ]


@pytest.mark.trace("T-RUL-SEC-003")
@pytest.mark.parametrize(
    "name",
    [
        ".env.example",
        ".env.prod.sample",
        ".env.template",
        ".env.dist",
        ".env.defaults",
        ".env.tpl",
        "my.env",
        "key.pem.txt",
        "id_rsa.pub",
        "a.tfstate.backup.example",
    ],
)
def test_safe_name_near_misses(tmp_path: Path, name: str) -> None:
    assert verdict(audit(build(tmp_path / "repo", {name: ""})), "SEC-003") == NO_VIOLATION


@pytest.mark.trace("T-RUL-SEC-003")
def test_sensitive_name_subjects_and_coverage(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Simulated link and offline entries and directory listing denial."""
    root = build(tmp_path / "repo", {"src": {".env": {}}, "node_modules": {".env": "x"}})
    assert verdict(audit(root), "SEC-003") == NO_SUBJECT
    (root / ".env").write_bytes(b"")
    (root / "app.txt").write_bytes(b"")
    with monkeypatch.context() as faults:
        linked = audit(root, faults, links=[".env"], unlisted=["src"])
    assert verdict(linked, "SEC-003") == VIOLATION
    with monkeypatch.context() as faults:
        offline = audit(root, faults, offline=[".env"])
    assert verdict(offline, "SEC-003") == NOT_INSPECTABLE
    assert reasons(offline, "SEC-003") == ("offline_file",)
    (root / ".env").rename(root / "example.txt")
    with monkeypatch.context() as faults:
        assert verdict(audit(root, faults, offline=["example.txt"]), "SEC-003") == NO_VIOLATION
    assert verdict(audit(root, monkeypatch, unlisted=["src"]), "SEC-003") == NOT_INSPECTABLE


@pytest.mark.trace("T-RUL-SEC-004")
@pytest.mark.parametrize(
    "line",
    [
        ".env",
        "/.env",
        ".env*",
        "/.env*",
        ".env.*",
        "/.env.*",
        "*.env",
        "*.env*",
        "**/.env",
        "**/.env*",
    ],
)
def test_environment_ignore_pattern_is_exact(tmp_path: Path, line: str) -> None:
    outcome = audit(build(tmp_path / "repo", {".gitignore": f"  {line}\t\r\n"}))
    assert verdict(outcome, "SEC-004") == PASS


@pytest.mark.trace("T-RUL-SEC-004")
@pytest.mark.parametrize(
    ("value", "expected", "issue"),
    [
        ("# .env\n", PREREQ_FAILED, ()),
        ("\n", PREREQ_FAILED, ()),
        ("!.env\n", ABSENT, ()),
        (".env.local\n", ABSENT, ()),
        (".ENV\n", ABSENT, ()),
        (".env # comment\n", ABSENT, ()),
        (".env/\n", ABSENT, ()),
        (b"\xff.env", PREREQ_INCONCLUSIVE, ("prerequisite_inconclusive",)),
    ],
)
def test_environment_ignore_prerequisite_and_near_misses(
    tmp_path: Path, value: str | bytes, expected: tuple[str, str], issue: tuple[str, ...]
) -> None:
    outcome = audit(build(tmp_path / "repo", {".gitignore": value}))
    assert verdict(outcome, "SEC-004") == expected
    assert reasons(outcome, "SEC-004") == issue


@pytest.mark.trace("T-RUL-SEC-004")
def test_environment_ignore_compares_all_matching_candidates(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An unavailable unrelated file does not affect environment ignore evidence."""
    root = build(tmp_path / "repo", {".gitignore": ".env\n!ignore\n", "other": "x"})
    outcome = audit(root, monkeypatch, unread=["other"])
    assert verdict(outcome, "SEC-004") == PASS


@pytest.mark.trace("T-RUL-SEC-005")
@pytest.mark.parametrize(
    ("directory", "name"),
    [
        (None, "renovate.json"),
        (None, "renovate.json5"),
        (None, ".renovaterc"),
        (None, ".renovaterc.json"),
        (None, ".renovaterc.json5"),
        (".github", "dependabot.yml"),
        (".github", "dependabot.yaml"),
        (".github", "renovate.json"),
        (".github", "renovate.json5"),
        (".gitlab", "renovate.json"),
        (".gitlab", "renovate.json5"),
    ],
)
def test_dependency_update_locations_and_nonempty_size(
    tmp_path: Path,
    directory: str | None,
    name: str,
) -> None:
    tree = {name: "?"} if directory is None else {directory: {name: "?"}}
    root = build(tmp_path / "repo", tree)
    assert verdict(audit(root), "SEC-005") == PASS
    (root / (directory or ".") / name).write_bytes(b"")
    assert verdict(audit(root), "SEC-005") == ABSENT


@pytest.mark.trace("T-RUL-SEC-005")
def test_dependency_update_gaps_are_location_specific(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Simulated link, lstat failure and listing denial in relevant scopes."""
    root = build(tmp_path / "repo", {".github": {"dependabot.yml": "x"}, "other": {}})
    assert verdict(audit(root, monkeypatch, unlisted=["other"]), "SEC-005") == PASS
    for paths, expected in (
        ({"links": [".github/dependabot.yml"]}, "link_not_followed"),
        ({"unknown": [".github/dependabot.yml"]}, "permission_denied"),
        ({"unlisted": [".github"]}, "permission_denied"),
    ):
        with monkeypatch.context() as faults:
            outcome = audit(root, faults, **paths)
        assert verdict(outcome, "SEC-005") == NOT_INSPECTABLE
        assert reasons(outcome, "SEC-005") == (expected,)
