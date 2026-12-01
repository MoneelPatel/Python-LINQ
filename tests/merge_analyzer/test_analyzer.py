"""Tests for merge_analyzer/analyzer.py: scopes and candidate pairing."""

import textwrap

from merge_analyzer.analyzer import analyze_file, analyze_source


def analyze(code: str):
    return analyze_source(textwrap.dedent(code))


def test_no_queries_means_no_reports():
    assert analyze("x = 1\n") == []


def test_unrelated_queries_are_not_paired():
    assert analyze("""
        a = Query(xs).to_list()
        b = Query(ys).where(f).to_list()
    """) == []


def test_pairs_when_consumer_source_mentions_producer():
    [report] = analyze("""
        a = Query(xs).to_list()
        b = Query(a + c).where(f).to_list()
    """)
    assert report.candidate.producer.target == "a"
    assert not report.mergeable


def test_one_producer_two_consumers_gives_two_reports():
    reports = analyze("""
        a = Query(xs).where(f).to_list()
        b = Query(a).where(g).to_list()
        c = Query(a).where(h).to_list()
    """)
    assert [r.candidate.consumer.lineno for r in reports] == [3, 4]
    assert all(r.mergeable for r in reports)
    assert reports[0].other_uses == [4]


def test_chain_of_three_queries():
    reports = analyze("""
        a = Query(xs).where(f).to_list()
        b = Query(a).where(g).to_list()
        c = Query(b).where(h).to_list()
    """)
    assert [(r.candidate.producer.target, r.mergeable) for r in reports] == [("a", True), ("b", True)]


def test_functions_are_separate_scopes():
    reports = analyze("""
        a = Query(xs).where(f).to_list()
        def g():
            b = Query(a).where(h).to_list()
    """)
    # `a` is a module variable used inside g, but g's body is analyzed on its own,
    # so the two queries are never paired.
    assert reports == []


def test_methods_are_analyzed():
    [report] = analyze("""
        class Repo:
            def adults(self):
                a = Query(self.people).where(f).to_list()
                return Query(a).where(g).to_list()
    """)
    assert report.scope == "adults"
    assert report.mergeable


def test_rewrite_only_for_mergeable_pairs():
    [report] = analyze("""
        a = Query(xs).where(f).to_list()
        b = Query(a).select(g).to_list()
    """)
    assert report.rewrite is None


def test_analyze_file(tmp_path):
    path = tmp_path / "sample.py"
    path.write_text("a = Query(xs).where(f).to_list()\nb = Query(a).where(g).to_list()\n")
    [report] = analyze_file(path)
    assert report.mergeable
