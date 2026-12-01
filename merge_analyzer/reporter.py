"""Turn MergeReports into readable text or JSON. No analysis happens here.

Change this file to change how results look; change merge_rules.py to change
what the results are.
"""

import json
import textwrap
from typing import Any

from merge_analyzer.analyzer import MergeReport

_INDENT = "    "


def format_text(reports: list[MergeReport], filename: str) -> str:
    """A human-readable report: a summary line, then one section per pair."""
    mergeable = sum(1 for r in reports if r.mergeable)
    lines = [f"Merge analysis for {filename}",
             f"{len(reports)} candidate pair(s): {mergeable} mergeable, "
             f"{len(reports) - mergeable} not mergeable."]
    for number, report in enumerate(reports, start=1):
        lines.append("")
        lines.extend(_format_one(number, report))
    return "\n".join(lines) + "\n"


def format_json(reports: list[MergeReport], filename: str) -> str:
    """The same information as format_text, as JSON for other tools."""
    return json.dumps({"file": filename, "pairs": [_as_dict(r) for r in reports]}, indent=2)


def _format_one(number: int, report: MergeReport) -> list[str]:
    a, b = report.candidate.producer, report.candidate.consumer
    verdict = "MERGEABLE" if report.mergeable else "NOT MERGEABLE"
    lines = [f"[{number}] {verdict}: '{a.target}' (line {a.lineno}) -> line {b.lineno}"
             f"  [scope: {report.scope}]",
             f"{_INDENT}A: {a.code}",
             f"{_INDENT}B: {b.code}"]
    for result in report.results:
        mark = "PASS" if result.passed else "FAIL"
        lines.append(f"{_INDENT}{mark}  {result.rule}: {result.reason}")
    lines.append(f"{_INDENT}NOTE  {_usage_note(report)}")
    if report.rewrite:
        lines.append(f"{_INDENT}Before:")
        lines.append(textwrap.indent(report.rewrite.before, _INDENT * 2))
        lines.append(f"{_INDENT}After:")
        lines.append(textwrap.indent(report.rewrite.after, _INDENT * 2))
    return lines


def _usage_note(report: MergeReport) -> str:
    name = report.candidate.producer.target
    if report.other_uses:
        where = ", ".join(str(line) for line in report.other_uses)
        return f"'{name}' is also used on line(s) {where}, so A's assignment must be kept"
    return f"'{name}' is not used anywhere else, so A's assignment can be removed"


def _as_dict(report: MergeReport) -> dict[str, Any]:
    a, b = report.candidate.producer, report.candidate.consumer
    return {
        "scope": report.scope,
        "mergeable": report.mergeable,
        "producer": {"line": a.lineno, "variable": a.target, "code": a.code},
        "consumer": {"line": b.lineno, "code": b.code},
        "rules": [{"rule": r.rule, "passed": r.passed, "reason": r.reason} for r in report.results],
        "intermediate_used_on_lines": report.other_uses,
        "merged_query": report.rewrite.merged_query if report.rewrite else None,
        "producer_removed": report.rewrite.producer_removed if report.rewrite else None,
    }
