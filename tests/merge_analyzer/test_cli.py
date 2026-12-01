"""Tests for merge_analyzer/cli.py."""

import json
import subprocess
import sys
from pathlib import Path

from merge_analyzer.cli import main

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SAMPLE = "a = Query(xs).where(f).to_list()\nb = Query(a).where(g).to_list()\n"


def write(tmp_path: Path, code: str) -> str:
    path = tmp_path / "sample.py"
    path.write_text(code)
    return str(path)


def test_text_output(tmp_path, capsys):
    assert main([write(tmp_path, SAMPLE)]) == 0
    assert "1 mergeable" in capsys.readouterr().out


def test_json_output(tmp_path, capsys):
    assert main([write(tmp_path, SAMPLE), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["pairs"][0]["mergeable"] is True


def test_show_source_prints_rewritten_file(tmp_path, capsys):
    main([write(tmp_path, SAMPLE), "--show-source"])
    assert "whole file after merging" in capsys.readouterr().out


def test_missing_file(tmp_path, capsys):
    assert main([str(tmp_path / "nope.py")]) == 2
    assert "cannot read" in capsys.readouterr().err


def test_syntax_error(tmp_path, capsys):
    assert main([write(tmp_path, "def broken(:\n")]) == 2
    assert "not valid Python" in capsys.readouterr().err


def test_runs_as_python_dash_m(tmp_path):
    completed = subprocess.run([sys.executable, "-m", "merge_analyzer", write(tmp_path, SAMPLE)],
                               cwd=PROJECT_ROOT, capture_output=True, text=True)
    assert completed.returncode == 0
    assert "MERGEABLE" in completed.stdout
