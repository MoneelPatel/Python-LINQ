"""Tests for merge_analyzer/rewriter.py."""

import ast
import textwrap

from merge_analyzer.analyzer import analyze_source
from merge_analyzer.rewriter import RewriteResult


def rewrite_of(code: str) -> RewriteResult:
    [report] = analyze_source(textwrap.dedent(code))
    assert report.rewrite is not None, "expected a mergeable pair"
    return report.rewrite


def test_merged_query_appends_consumer_filters_and_terminal():
    result = rewrite_of("""
        a = Query(xs).where(f).to_list()
        b = Query(a).where(g).count()
    """)
    assert result.merged_query == "Query(xs).where(f).where(g).count()"


def test_consumer_filters_go_after_producer_select():
    result = rewrite_of("""
        a = Query(xs).where(f).select(s).to_list()
        b = Query(a).where(g).to_list()
    """)
    assert result.merged_query == "Query(xs).where(f).select(s).where(g).to_list()"


def test_lazy_producer_is_used_whole():
    result = rewrite_of("""
        a = Query(xs).where(f)
        b = Query(a).where(g).to_list()
    """)
    assert result.merged_query == "Query(xs).where(f).where(g).to_list()"


def test_keyword_arguments_are_kept():
    result = rewrite_of("""
        a = Query(xs).where(f).to_list()
        b = Query(a).where(g).first_or_default(default=0)
    """)
    assert result.merged_query.endswith(".first_or_default(default=0)")


def test_unused_producer_is_removed():
    result = rewrite_of("""
        a = Query(xs).where(f).to_list()
        b = Query(a).where(g).to_list()
    """)
    assert result.producer_removed
    assert result.new_source == "b = Query(xs).where(f).where(g).to_list()"
    assert result.after == "b = Query(xs).where(f).where(g).to_list()"


def test_producer_is_kept_when_used_elsewhere():
    result = rewrite_of("""
        a = Query(xs).where(f).to_list()
        b = Query(a).where(g).to_list()
        print(a)
    """)
    assert not result.producer_removed
    assert result.new_source.splitlines() == [
        "a = Query(xs).where(f).to_list()",
        "b = Query(xs).where(f).where(g).to_list()",
        "print(a)",
    ]


def test_before_shows_both_original_statements():
    result = rewrite_of("""
        a = Query(xs).where(f).to_list()
        b = Query(a).where(g).to_list()
    """)
    assert result.before == "a = Query(xs).where(f).to_list()\nb = Query(a).where(g).to_list()"


def test_consumer_inside_if_test():
    result = rewrite_of("""
        a = Query(xs).where(f).to_list()
        if Query(a).where(g).any():
            print(1)
    """)
    assert result.after == "Query(xs).where(f).where(g).any()"
    assert result.new_source.startswith("if Query(xs).where(f).where(g).any():")


def test_removing_producer_never_leaves_an_empty_block():
    result = rewrite_of("""
        with ctx:
            a = Query(xs).where(f).to_list()
        b = Query(a).where(g).to_list()
    """)
    ast.parse(result.new_source)   # must still be valid Python
    assert "pass" in result.new_source


def test_rewriter_does_not_modify_the_analyzed_tree():
    code = "a = Query(xs).where(f).to_list()\nb = Query(a).where(g).to_list()\n"
    [report] = analyze_source(code)
    assert report.candidate.consumer.code == "Query(a).where(g).to_list()"
