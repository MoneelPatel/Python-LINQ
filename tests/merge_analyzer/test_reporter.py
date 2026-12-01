"""Tests for merge_analyzer/reporter.py."""

import json

from merge_analyzer.analyzer import analyze_source
from merge_analyzer.reporter import format_json, format_text

MERGEABLE = "a = Query(xs).where(f).to_list()\nb = Query(a).where(g).to_list()\n"
NOT_MERGEABLE = "a = Query(xs).where(f).to_list()\na.append(1)\nb = Query(a).where(g).to_list()\n"


def test_text_summary_line():
    text = format_text(analyze_source(MERGEABLE), "demo.py")
    assert "Merge analysis for demo.py" in text
    assert "1 candidate pair(s): 1 mergeable, 0 not mergeable." in text


def test_text_shows_verdict_rules_and_rewrite():
    text = format_text(analyze_source(MERGEABLE), "demo.py")
    assert "[1] MERGEABLE: 'a' (line 1) -> line 2" in text
    assert "PASS  consumer_only_filters" in text
    assert "can be removed" in text
    assert "Before:" in text and "After:" in text
    assert "b = Query(xs).where(f).where(g).to_list()" in text


def test_text_shows_failures_without_rewrite():
    text = format_text(analyze_source(NOT_MERGEABLE), "demo.py")
    assert "NOT MERGEABLE" in text
    assert "FAIL  intermediate_not_changed_between" in text
    assert "must be kept" in text
    assert "After:" not in text


def test_text_with_no_pairs():
    assert "0 candidate pair(s)" in format_text([], "empty.py")


def test_json_contains_same_information():
    data = json.loads(format_json(analyze_source(MERGEABLE + "\n" + NOT_MERGEABLE.replace("a", "c")), "demo.py"))
    assert data["file"] == "demo.py"
    first, second = data["pairs"]
    assert first["mergeable"] is True
    assert first["merged_query"] == "Query(xs).where(f).where(g).to_list()"
    assert first["producer_removed"] is True
    assert second["mergeable"] is False
    assert second["merged_query"] is None
    assert any(not rule["passed"] for rule in second["rules"])
