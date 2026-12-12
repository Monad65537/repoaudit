"""GitHub-flavored Markdown report renderer (SPECIFICATION.md Section 9.4)."""

from collections.abc import Iterable, Sequence

from repoaudit.reporting.sanitize import markdown_text
from repoaudit.reporting.serialize import Report, Scan
from repoaudit.threshold import display_threshold


def _table(headers: Sequence[str], rows: Iterable[Sequence[str | int]]) -> list[str]:
    def row(cells: Sequence[str | int]) -> str:
        return "| " + " | ".join(markdown_text(str(cell)) for cell in cells) + " |"

    separator = "| " + " | ".join(["---"] * len(headers)) + " |"
    return [row(headers), separator, *(row(cells) for cells in rows)]


def _scan_details(scan: Scan) -> list[str]:
    lines = [
        *_table(("Statistic", "Count"), scan["statistics"].items()),
        "",
        "### Limits",
        "",
        *_table(("Limit", "Value"), scan["limits"].items()),
        "",
        f"### Exclusions ({len(scan['excluded'])})",
        "",
    ]
    if scan["excluded"]:
        lines.extend(
            _table(("Path", "Group"), ((item["path"], item["group"]) for item in scan["excluded"]))
        )
    else:
        lines.append("None.")
    lines.extend(("", f"### Skips ({len(scan['skipped'])} shown of {scan['skipped_total']})", ""))
    if scan["skipped"]:
        lines.extend(
            _table(
                ("Path", "Reason", "Detail"),
                ((item["path"], item["reason"], item["detail"] or "") for item in scan["skipped"]),
            )
        )
    else:
        lines.append("None.")
    lines.extend(("", f"### Diagnostics ({len(scan['diagnostics'])})", ""))
    if scan["diagnostics"]:
        lines.extend(
            _table(
                ("Path", "Code", "Detail"),
                (
                    (item["path"], item["code"], item["detail"] or "")
                    for item in scan["diagnostics"]
                ),
            )
        )
    else:
        lines.append("None.")
    return lines


def render(report: Report) -> str:
    """Return a Markdown report with repository-controlled strings escaped by context."""
    scan, target, summary = report["scan"], report["target"], report["summary"]
    state = (
        "complete" if scan["complete"] else f"INCOMPLETE ({', '.join(scan['incomplete_reasons'])})"
    )
    fields: list[tuple[str, str | int]] = [
        ("Target", target["name"]),
        ("VCS", target["vcs"] or "none"),
        ("Report schema", report["schema_version"]),
        ("Scan", state),
        ("Score", f"{summary['score']}/{summary['max_score']}"),
        ("Upper bound", summary["score_upper_bound"]),
        ("Inconclusive points", summary["inconclusive_points"]),
        (
            "Rules",
            f"{summary['rules_total']} total, {summary['rules_passed']} pass, "
            f"{summary['rules_failed']} fail, {summary['rules_inconclusive']} inconclusive",
        ),
    ]
    if summary["threshold"] is not None:
        verdict = "met" if summary["threshold_met"] else "not met"
        fields.append(("Threshold", f"{display_threshold(summary['threshold'])} ({verdict})"))

    lines = [
        f"# RepoAudit {report['tool']['version']} - repository hygiene report",
        "",
        *_table(("Summary", "Value"), fields),
        "",
        "## Categories",
        "",
        *_table(
            ("Category", "Score", "Upper bound", "Pass", "Fail", "Inconclusive"),
            (
                (
                    item["title"],
                    f"{item['score']}/{item['max_points']}",
                    item["score"] + item["inconclusive_points"],
                    item["rules_passed"],
                    item["rules_failed"],
                    item["rules_inconclusive"],
                )
                for item in report["categories"]
            ),
        ),
        "",
        "## Rules",
        "",
        *_table(
            ("ID", "Rule", "Status", "Points", "Basis", "Summary", "Evidence", "Unavailable"),
            (
                (
                    item["id"],
                    item["title"],
                    item["status"],
                    f"{item['points']}/{item['weight']}",
                    item["basis"],
                    item["summary"],
                    ", ".join(item["evidence"]),
                    ", ".join(item["inconclusive_reasons"]),
                )
                for item in report["rules"]
            ),
        ),
        "",
        "## Findings",
        "",
    ]
    if report["findings"]:
        lines.extend(
            _table(
                ("ID", "Rule", "Severity", "Confidence", "Path", "Line", "Code", "Finding"),
                (
                    (
                        item["id"],
                        item["rule_id"],
                        item["severity"],
                        item["confidence"],
                        item["path"] or "",
                        item["line"] or "",
                        item["code"],
                        item["message"],
                    )
                    for item in report["findings"]
                ),
            )
        )
    else:
        lines.append("None.")
    lines.extend(("", "## Recommendations", ""))
    if not report["recommendations"]:
        lines.append("None.")
    for index, item in enumerate(report["recommendations"], 1):
        description = f"[{item['rule_id']}, {item['points_available']} points] {item['text']}"
        lines.append(f"{index}. {markdown_text(description)}")
    lines.extend(("", "## Scan details", "", *_scan_details(scan), "", "## Limitations", ""))
    lines.extend(f"- {markdown_text(item)}" for item in report["limitations"])
    lines.extend(("", "## Disclaimer", "", report["disclaimer"]))
    return "\n".join(lines) + "\n"
