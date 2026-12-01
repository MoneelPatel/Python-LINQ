"""Keep the examples/ folder working: every script runs, and the demos give the documented verdicts."""

import subprocess
import sys
from pathlib import Path

import pytest

from merge_analyzer.analyzer import analyze_file

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


@pytest.mark.parametrize("script", sorted(EXAMPLES.glob("*.py")), ids=lambda p: p.name)
def test_example_runs(script):
    completed = subprocess.run([sys.executable, str(script)], capture_output=True, text=True,
                               cwd=EXAMPLES.parent)
    assert completed.returncode == 0, completed.stderr


def test_mergeable_demo_is_all_mergeable():
    reports = analyze_file(EXAMPLES / "mergeable_demo.py")
    assert len(reports) == 3
    assert all(report.mergeable for report in reports)


def test_not_mergeable_demo_is_all_refused():
    reports = analyze_file(EXAMPLES / "not_mergeable_demo.py")
    assert len(reports) == 8
    assert not any(report.mergeable for report in reports)
