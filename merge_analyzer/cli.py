"""Command-line entry point:  python -m merge_analyzer path/to/file.py [--json] [--show-source]

Reads the file, runs analyzer.analyze_source, prints reporter output.
Exit codes: 0 = analysis ran, 2 = the file could not be read or parsed.
"""

import argparse
import sys
from typing import Optional

from merge_analyzer.analyzer import MergeReport, analyze_source
from merge_analyzer.reporter import format_json, format_text


def main(argv: Optional[list[str]] = None) -> int:
    args = _parse_arguments(argv)
    try:
        with open(args.path, encoding="utf-8") as file:
            source = file.read()
        reports = analyze_source(source)
    except OSError as error:
        print(f"error: cannot read {args.path}: {error.strerror}", file=sys.stderr)
        return 2
    except SyntaxError as error:
        print(f"error: {args.path} is not valid Python (line {error.lineno}): {error.msg}",
              file=sys.stderr)
        return 2
    output = format_json(reports, args.path) if args.json else format_text(reports, args.path)
    print(output)
    if args.show_source:
        _print_merged_sources(reports)
    return 0


def _parse_arguments(argv: Optional[list[str]]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m merge_analyzer",
        description="Find pylinq queries that can be merged into one.")
    parser.add_argument("path", help="Python file to analyze (it is never executed)")
    parser.add_argument("--json", action="store_true", help="print JSON instead of text")
    parser.add_argument("--show-source", action="store_true",
                        help="also print the whole rewritten file for each mergeable pair")
    return parser.parse_args(argv)


def _print_merged_sources(reports: list[MergeReport]) -> None:
    for report in reports:
        if report.rewrite:
            print(f"# ---- whole file after merging into line {report.candidate.consumer.lineno} ----")
            print(report.rewrite.new_source)
