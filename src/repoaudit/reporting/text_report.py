"""Plain-text report renderer (SPECIFICATION.md Section 9.3)."""

from repoaudit.reporting.serialize import Report, Scan
from repoaudit.threshold import display_threshold

_STATUS_LABELS = {"pass": "PASS", "fail": "FAIL", "inconclusive": "????"}


def _scan_details(scan: Scan) -> list[str]:
    lines = [f"  {name}: {value}" for name, value in scan["statistics"].items()]
    lines.append("  Limits")
    lines.extend(f"    {name}: {value}" for name, value in scan["limits"].items())
    lines.append(f"  Exclusions ({len(scan['excluded'])})")
    lines.extend(f"    {item['path']} ({item['group']})" for item in scan["excluded"])
    lines.append(f"  Skips ({len(scan['skipped'])} shown of {scan['skipped_total']})")
    for item in scan["skipped"]:
        detail = f" ({item['detail']})" if item["detail"] is not None else ""
        lines.append(f"    {item['path']}: {item['reason']}{detail}")
    lines.append(f"  Diagnostics ({len(scan['diagnostics'])})")
    for diagnostic in scan["diagnostics"]:
        detail = f" ({diagnostic['detail']})" if diagnostic["detail"] is not None else ""
        lines.append(f"    {diagnostic['path']}: {diagnostic['code']}{detail}")
    return lines


def render(report: Report) -> str:
    """Return the terminal-safe plain-text report with one trailing LF."""
    summary = report["summary"]
    target = report["target"]
    lines = [
        f"RepoAudit {report['tool']['version']} - repository hygiene report",
        f"Target: {target['name']}",
        f"Score: {summary['score']}/{summary['max_score']} "
        f"(inconclusive: {summary['inconclusive_points']} points, "
        f"upper bound {summary['score_upper_bound']})",
    ]
    if summary["threshold"] is not None:
        verdict = "met" if summary["threshold_met"] else "not met"
        lines.append(f"Threshold: {display_threshold(summary['threshold'])} ({verdict})")
    scan = report["scan"]
    state = (
        "complete" if scan["complete"] else f"INCOMPLETE ({', '.join(scan['incomplete_reasons'])})"
    )
    lines.extend(
        (
            f"Scan: {state}",
            f"Report schema: {report['schema_version']} | VCS: {target['vcs'] or 'none'}",
            "",
            "Categories",
        )
    )
    for category in report["categories"]:
        upper = category["score"] + category["inconclusive_points"]
        lines.append(
            f"  {category['title']:<24} {category['score']:>2}/{category['max_points']:<2} "
            f"(upper bound {upper}, {category['rules_passed']} pass, "
            f"{category['rules_failed']} fail, {category['rules_inconclusive']} inconclusive)"
        )

    lines.extend(("", "Rules"))
    for rule in report["rules"]:
        lines.append(
            f"  {_STATUS_LABELS[rule['status']]}  {rule['id']}  {rule['title']:<60} "
            f"{rule['points']}/{rule['weight']}"
        )
        lines.append(f"        {rule['summary']}")
        basis = f"{rule['basis']} ({rule['archetype']}, {rule['confidence']})"
        if rule["prerequisite"] is not None:
            basis += f", prerequisite {rule['prerequisite']}"
        lines.append(f"        Basis: {basis}")
        if rule["evidence"]:
            lines.append(f"        Evidence: {', '.join(rule['evidence'])}")
        if rule["inconclusive_reasons"]:
            lines.append(f"        Unavailable: {', '.join(rule['inconclusive_reasons'])}")

    lines.extend(("", "Findings"))
    if not report["findings"]:
        lines.append("  None.")
    for finding in report["findings"]:
        location = f" {finding['path']}" if finding["path"] is not None else ""
        if finding["line"] is not None:
            location += f":{finding['line']}"
        lines.append(
            f"  [{finding['severity']}] {finding['rule_id']}{location} {finding['message']} "
            f"({finding['confidence']}, {finding['id']}, {finding['code']})"
        )

    lines.extend(("", "Recommendations"))
    if not report["recommendations"]:
        lines.append("  None.")
    for index, item in enumerate(report["recommendations"], 1):
        lines.append(
            f"  {index}. [{item['rule_id']}, {item['points_available']} points] {item['text']}"
        )

    lines.extend(("", "Scan details", *_scan_details(scan), "", "Limitations"))
    lines.extend(f"  - {limitation}" for limitation in report["limitations"])
    lines.extend(("", "Disclaimer", f"  {report['disclaimer']}"))
    return "\n".join(lines) + "\n"
