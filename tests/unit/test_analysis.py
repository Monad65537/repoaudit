"""Single-pass content analysis (SPECIFICATION.md Sections 5.5, 5.6 and 10)."""

from pathlib import Path
from typing import ClassVar

import pytest

from helpers.repo_builder import build
from helpers.secrets_factory import aws_access_key_id
from repoaudit.analysis import Analysis, analyze, read_order
from repoaudit.facts.names import is_priority, needs_content
from repoaudit.limits import ScanLimits
from repoaudit.models import (
    Classification,
    Content,
    Encoding,
    FileAnalysis,
    FileRead,
    Inventory,
    SecretHit,
    SkipReason,
)
from repoaudit.paths import RelPath, validate_root
from repoaudit.reader import FileReader
from repoaudit.scanner import scan


def p(*parts: str) -> RelPath:
    return RelPath(parts)


class CountingReader(FileReader):
    """Records every read request (real reads; nothing is simulated)."""

    instances: ClassVar[list["CountingReader"]] = []

    def __init__(self, inventory: Inventory, limits: ScanLimits) -> None:
        super().__init__(inventory, limits)
        self.requests: list[RelPath] = []
        CountingReader.instances.append(self)

    def read(self, path: RelPath) -> FileRead:
        self.requests.append(path)
        return super().read(path)


def run(root: Path, **limits: int) -> tuple[Analysis, CountingReader]:
    inventory = scan(validate_root(str(root)), ScanLimits(**limits))
    CountingReader.instances.clear()
    analysis = analyze(inventory, ScanLimits(**limits), reader_factory=CountingReader)
    return analysis, CountingReader.instances[0]


@pytest.mark.trace("T-RD-007")
def test_priority_files_are_read_before_others_under_a_tight_budget(tmp_path: Path) -> None:
    """Real reads; the budget admits exactly the priority files."""
    root = build(
        tmp_path / "repo",
        {
            "a.py": "1" * 50,
            "README.md": "r" * 50,
            "pyproject.toml": "[project]\n" + "#" * 40,
            "src": {"big.py": "2" * 50},
            ".github": {"workflows": {"ci.yml": "c" * 50}},
        },
    )
    analysis, reader = run(
        root, max_total_read_bytes=150, max_file_bytes=100, binary_sniff_bytes=64
    )
    assert [path.display() for path in analysis.order] == [
        ".github/workflows/ci.yml",
        "README.md",
        "pyproject.toml",
        "a.py",
        "src/big.py",
    ]
    assert reader.requests == list(analysis.order)
    status = {
        item.path.display(): (item.classification, item.skip_reason) for item in analysis.files
    }
    assert status["README.md"] == (Classification.TEXT, None)
    assert status["pyproject.toml"] == (Classification.TEXT, None)
    assert status[".github/workflows/ci.yml"] == (Classification.TEXT, None)
    assert status["a.py"] == (Classification.UNREAD, SkipReason.READ_BUDGET_EXHAUSTED)
    assert status["src/big.py"] == (Classification.UNREAD, SkipReason.READ_BUDGET_EXHAUSTED)
    assert analysis.statistics == reader.statistics
    assert analysis.statistics.bytes_read == 150
    assert [skip.path.display() for skip in analysis.read_skips] == ["a.py", "src/big.py"]


def test_each_file_is_read_exactly_once_and_dot_git_is_not_read(tmp_path: Path) -> None:
    root = build(tmp_path / "repo", {"a.txt": "a", "b": {"c.py": "c"}, ".git": "gitdir: x"})
    analysis, reader = run(root)
    assert sorted(reader.requests) == [p("a.txt"), p("b", "c.py")]
    assert len(set(reader.requests)) == len(reader.requests)
    assert [item.path for item in analysis.files] == [p("a.txt"), p("b", "c.py")]
    assert analysis.file(p(".git")) is None


def test_content_is_retained_only_where_rules_need_it(tmp_path: Path) -> None:
    root = build(
        tmp_path / "repo",
        {
            "README.md": "# Demo\n",
            "LICENSE": "MIT",
            ".gitignore": ".env\n",
            "requirements-dev.txt": "x==1\n",
            "notes.md": "n",
            "src": {"README.md": "nested", "app.py": "x = 1\n"},
            ".github": {"workflows": {"ci.yml": "on: push\n"}, "CODEOWNERS": "*"},
        },
    )
    analysis, _ = run(root)
    retained = sorted(item.path.display() for item in analysis.files if item.content is not None)
    assert retained == [
        ".github/workflows/ci.yml",
        ".gitignore",
        "LICENSE",
        "README.md",
        "requirements-dev.txt",
    ]


def test_secrets_are_scanned_in_every_text_file_without_retaining_content(
    tmp_path: Path,
) -> None:
    key = aws_access_key_id()
    root = build(
        tmp_path / "repo",
        {"a.py": f"x\n{key}\n", "b.bin": b"\x00" + key.encode(), "c.md": f"{key} {key}"},
    )
    analysis, _ = run(root)
    hits = {item.path.display(): [(h.pattern_id, h.line) for h in item.secret_hits]
            for item in analysis.files}  # fmt: skip
    assert hits == {
        "a.py": [("aws-access-key-id", 2)],
        "b.bin": [],  # binary files are out of scope
        "c.md": [("aws-access-key-id", 1)] * 2,
    }
    for item in analysis.files:
        assert item.content is None
        assert key not in repr(item)


def test_per_file_cap_is_applied_through_the_limits(tmp_path: Path) -> None:
    key = aws_access_key_id()
    root = build(tmp_path / "repo", {"a.txt": "\n".join([key] * 5)})
    analysis, _ = run(root, max_secret_hits_per_file=2)
    item = analysis.file(p("a.txt"))
    assert item is not None
    assert [hit.line for hit in item.secret_hits] == [1, 2]
    assert item.secret_hit_total == 5


def test_text_issue_distinguishes_unavailable_evidence(tmp_path: Path) -> None:
    root = build(
        tmp_path / "repo",
        {"t.txt": "x", "b.bin": b"\x00\x01", "u.txt": b"\xff\xfe\xfa\x00\xfa" * 0 + b"\xe9t\xe9"},
    )
    analysis, _ = run(root)
    issues = {item.path.name: item.text_issue for item in analysis.files}
    assert issues["t.txt"] is None
    assert issues["b.bin"] == "binary_content"
    assert issues["u.txt"] == "unsupported_encoding"
    diagnostics = [(d.code.value, d.path.name) for d in analysis.diagnostics]
    assert diagnostics == [("unsupported_encoding", "u.txt")]


def test_analysis_is_deterministic_and_immutable(tmp_path: Path) -> None:
    root = build(tmp_path / "repo", {"z.py": "1", "a.md": "2", "README": "3"})
    first, _ = run(root)
    second, _ = run(root)
    assert first == second
    assert read_order(scan(validate_root(str(root)))) == tuple(
        e for e in scan(validate_root(str(root))).readable_files() if is_priority(e.path)
    ) + tuple(e for e in scan(validate_root(str(root))).readable_files() if not is_priority(e.path))
    with pytest.raises(AttributeError):
        first.files = ()  # type: ignore[misc]


def test_analysis_rejects_invalid_arguments(tmp_path: Path) -> None:
    inventory = scan(validate_root(str(build(tmp_path / "repo", {"a": "1"}))))
    with pytest.raises(TypeError):
        analyze("inventory")  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        analyze(inventory, "limits")  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        analyze(inventory, reader_factory=lambda inventory, limits: object())  # type: ignore[arg-type,return-value]
    with pytest.raises(ValueError, match="order"):
        Analysis(files=(), order=(p("a"),), statistics=analyze(inventory).statistics)


@pytest.mark.parametrize(
    ("path", "priority", "retained"),
    [
        (("README.md",), True, True),
        (("docs", "CHANGELOG.md"), True, False),
        (("tests", "conftest.py"), True, False),
        ((".github", "dependabot.yml"), True, False),
        ((".github", "CHANGELOG.md"), False, False),
        ((".gitlab", "renovate.json"), True, False),
        ((".circleci", "config.yml"), True, True),
        (("Jenkinsfile",), True, True),  # regression: root CI files were not priority reads
        ((".gitlab-ci.yml",), True, True),
        (("jest.config.js",), True, True),
        (("src", "pyproject.toml"), False, False),
        (("main.py",), False, False),
    ],
)
def test_priority_and_retention_predicates(
    path: tuple[str, ...], priority: bool, retained: bool
) -> None:
    assert is_priority(RelPath(path)) is priority
    assert needs_content(RelPath(path)) is retained


def test_file_analysis_validation() -> None:
    path = p("a.txt")
    with pytest.raises(ValueError, match="ordered"):
        FileAnalysis(
            path, Classification.TEXT, 1, Encoding.UTF_8, 1,
            secret_hits=(
                SecretHit("npm-token", 2),
                SecretHit("npm-token", 1),
            ),
            secret_hit_total=2,
        )  # fmt: skip
    with pytest.raises(ValueError, match="secret_hit_total"):
        FileAnalysis(path, Classification.TEXT, 1, Encoding.UTF_8, 1, secret_hit_total=-1)
    with pytest.raises(ValueError, match="only text"):
        FileAnalysis(path, Classification.BINARY, 1, secret_hit_total=1)
    with pytest.raises(ValueError, match="skip reason"):
        FileAnalysis(path, Classification.UNREAD, 0, skip_reason=SkipReason.EXCLUDED)
    with pytest.raises(ValueError, match="encoding"):
        FileAnalysis(
            path, Classification.TEXT, 1, Encoding.UTF_8, 1,
            content=Content(b"x", Encoding.UTF_16),
        )  # fmt: skip
    item = FileAnalysis(path, Classification.UNREAD, 0, skip_reason=SkipReason.IO_ERROR)
    assert item.text_issue == "io_error"
    assert item.skip is not None
    assert item.diagnostic is None
    assert not item.fully_read
    with pytest.raises(ValueError, match="read any bytes"):
        FileAnalysis(path, Classification.UNREAD, 1, skip_reason=SkipReason.READ_BUDGET_EXHAUSTED)
