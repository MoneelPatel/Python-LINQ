"""Tests for merge_analyzer/merge_rules.py.

Each snippet contains exactly one candidate pair. The SHOULD MERGE tests
check the overall verdict; the SHOULD NOT MERGE tests also check that the
RIGHT rule is the one that failed, so each rule is tested on its own.
"""

import textwrap

from merge_analyzer.analyzer import MergeReport, analyze_source
from merge_analyzer.merge_rules import MERGE_RULES, RuleResult


def only_report(code: str) -> MergeReport:
    [report] = analyze_source(textwrap.dedent(code))
    return report


def failed_rules(code: str) -> set[str]:
    return {r.rule for r in only_report(code).results if not r.passed}


def result_of(report: MergeReport, rule_name: str) -> RuleResult:
    [result] = [r for r in report.results if r.rule == rule_name]
    return result


# ---- SHOULD MERGE ----------------------------------------------------------------

def test_merge_simple_pair():
    report = only_report("""
        adults = Query(people).where(lambda p: p.age >= 18).to_list()
        names = Query(adults).where(lambda p: p.name < "M").to_list()
    """)
    assert report.mergeable


def test_merge_with_multiple_wheres_on_both_sides():
    assert only_report("""
        a = Query(xs).where(f).where(g).to_list()
        b = Query(a).where(h).where(k).to_list()
    """).mergeable


def test_merge_when_producer_has_select():
    assert only_report("""
        names = Query(people).where(lambda p: p.age > 18).select(lambda p: p.name).to_list()
        short = Query(names).where(lambda n: len(n) < 4).to_list()
    """).mergeable


def test_merge_with_other_terminals_on_consumer():
    assert only_report("""
        a = Query(xs).where(f).to_list()
        n = Query(a).where(g).count()
    """).mergeable


def test_merge_lazy_producer_and_lazy_consumer():
    assert only_report("""
        a = Query(xs).where(f)
        b = Query(a).where(g)
    """).mergeable


def test_merge_with_unrelated_statements_between():
    assert only_report("""
        a = Query(xs).where(f).to_list()
        print("hello")
        other = [1, 2]
        other.append(3)
        b = Query(a).where(g).to_list()
    """).mergeable


def test_merge_inside_a_function():
    report = only_report("""
        def run(xs):
            a = Query(xs).where(f).to_list()
            return Query(a).where(g).to_list()
    """)
    assert report.mergeable
    assert report.scope == "run"


def test_merge_inside_the_same_branch():
    assert only_report("""
        if flag:
            a = Query(xs).where(f).to_list()
            b = Query(a).where(g).to_list()
    """).mergeable


def test_merge_when_consumer_is_in_an_if_test():
    assert only_report("""
        a = Query(xs).where(f).to_list()
        if Query(a).where(g).any():
            print("yes")
    """).mergeable


def test_merge_when_producer_inputs_change_but_producer_is_lazy():
    # A lazy A already reads xs when B runs, so changing xs in between is fine.
    assert only_report("""
        a = Query(xs).where(f)
        xs.append(1)
        b = Query(a).where(g).to_list()
    """).mergeable


def test_merge_reports_other_uses_of_intermediate():
    report = only_report("""
        a = Query(xs).where(f).to_list()
        b = Query(a).where(g).to_list()
        print(len(a))
    """)
    assert report.mergeable
    assert report.other_uses == [4]


def test_every_rule_reports_a_reason_even_when_passing():
    report = only_report("""
        a = Query(xs).where(f).to_list()
        b = Query(a).where(g).to_list()
    """)
    assert len(report.results) == len(MERGE_RULES)
    assert all(r.passed and r.reason for r in report.results)


# ---- SHOULD NOT MERGE: one test (or more) per rule -----------------------------------

def test_no_merge_body_contains_try():
    assert "body_is_fully_modelled" in failed_rules("""
        a = Query(xs).where(f).to_list()
        try:
            pass
        except ValueError:
            pass
        b = Query(a).where(g).to_list()
    """)


def test_no_merge_consumer_source_is_an_expression():
    assert failed_rules("""
        a = Query(xs).where(f).to_list()
        b = Query(a + ys).where(g).to_list()
    """) == {"consumer_reads_producer_variable"}


def test_no_merge_producer_ends_in_non_list_terminal():
    assert "producer_result_can_be_inlined" in failed_rules("""
        a = Query(xs).where(f).to_set()
        b = Query(a).where(g).to_list()
    """)


def test_no_merge_producer_materialized_but_consumer_lazy():
    assert failed_rules("""
        a = Query(xs).where(f).to_list()
        b = Query(a).where(g)
    """) == {"producer_result_can_be_inlined"}


def test_no_merge_consumer_uses_select():
    assert failed_rules("""
        a = Query(xs).where(f).to_list()
        b = Query(a).select(g).to_list()
    """) == {"consumer_only_filters"}


def test_no_merge_consumer_uses_order_by():
    assert failed_rules("""
        a = Query(xs).where(f).to_list()
        b = Query(a).where(g).order_by(h).to_list()
    """) == {"consumer_only_filters"}


def test_no_merge_consumer_has_no_where():
    assert failed_rules("""
        a = Query(xs).where(f).to_list()
        n = Query(a).count()
    """) == {"consumer_only_filters"}


def test_no_merge_reassigned_in_a_branch():
    report = only_report("""
        a = Query(xs).where(f).to_list()
        if flag:
            a = []
        b = Query(a).where(g).to_list()
    """)
    assert not report.mergeable
    reason = result_of(report, "only_producer_definition_reaches").reason
    assert "line 4" in reason


def test_no_merge_producer_defined_in_a_loop():
    report = only_report("""
        for x in xs:
            a = Query(x).where(f).to_list()
        b = Query(a).where(g).to_list()
    """)
    reason = result_of(report, "only_producer_definition_reaches")
    assert not reason.passed
    assert "never assigned here" in reason.reason


def test_no_merge_producer_only_in_one_branch():
    assert "only_producer_definition_reaches" in failed_rules("""
        if flag:
            a = Query(xs).where(f).to_list()
        b = Query(a).where(g).to_list()
    """)


def test_no_merge_intermediate_appended_to():
    assert failed_rules("""
        a = Query(xs).where(f).to_list()
        a.append(99)
        b = Query(a).where(g).to_list()
    """) == {"intermediate_not_changed_between"}


def test_no_merge_intermediate_item_assigned():
    assert "intermediate_not_changed_between" in failed_rules("""
        a = Query(xs).where(f).to_list()
        a[0] = 99
        b = Query(a).where(g).to_list()
    """)


def test_no_merge_intermediate_passed_to_unknown_function():
    assert "intermediate_not_changed_between" in failed_rules("""
        a = Query(xs).where(f).to_list()
        shuffle(a)
        b = Query(a).where(g).to_list()
    """)


def test_no_merge_intermediate_aliased():
    assert "intermediate_not_changed_between" in failed_rules("""
        a = Query(xs).where(f).to_list()
        alias = a
        b = Query(a).where(g).to_list()
    """)


def test_no_merge_intermediate_mutated_only_in_a_branch():
    assert "intermediate_not_changed_between" in failed_rules("""
        a = Query(xs).where(f).to_list()
        if flag:
            a.clear()
        b = Query(a).where(g).to_list()
    """)


def test_no_merge_intermediate_used_by_nested_function():
    assert "intermediate_not_changed_between" in failed_rules("""
        a = Query(xs).where(f).to_list()
        def grow():
            a.append(1)
        b = Query(a).where(g).to_list()
    """)


def test_no_merge_source_mutated_in_between():
    assert failed_rules("""
        a = Query(xs).where(f).to_list()
        xs.append(5)
        b = Query(a).where(g).to_list()
    """) == {"producer_inputs_unchanged_between"}


def test_no_merge_source_reassigned_in_between():
    assert failed_rules("""
        a = Query(xs).where(f).to_list()
        xs = []
        b = Query(a).where(g).to_list()
    """) == {"producer_inputs_unchanged_between"}


def test_no_merge_free_variable_reassigned():
    report = only_report("""
        limit = 18
        a = Query(people).where(lambda p: p.age > limit).to_list()
        limit = 65
        b = Query(a).where(g).to_list()
    """)
    result = result_of(report, "producer_inputs_unchanged_between")
    assert not result.passed
    assert "'limit'" in result.reason


def test_no_merge_free_variable_mutated():
    assert "producer_inputs_unchanged_between" in failed_rules("""
        a = Query(xs).where(lambda x: x in banned).to_list()
        banned.add(3)
        b = Query(a).where(g).to_list()
    """)


def test_no_merge_element_attribute_changed():
    assert failed_rules("""
        a = Query(people).where(lambda p: p.age > 18).to_list()
        people[0].age = 5
        b = Query(a).where(g).to_list()
    """) == {"producer_inputs_unchanged_between"}


def test_no_merge_element_changed_through_loop_variable():
    assert "producer_inputs_unchanged_between" in failed_rules("""
        a = Query(people).where(lambda p: p.age > 18).to_list()
        for p in people:
            p.age = 0
        b = Query(a).where(g).to_list()
    """)


def test_no_merge_consumer_in_loop_reassigns_source():
    # On the second iteration B would see a NEW xs if merged, but the OLD a if not.
    reports = analyze_source(textwrap.dedent("""
        a = Query(xs).where(f).to_list()
        for i in range(3):
            xs = Query(a).where(g).to_list()
    """))
    # (There is also a second pair, xs -> a, which is not what this test is about.)
    [report] = [r for r in reports if r.candidate.producer.target == "a"]
    assert not result_of(report, "producer_inputs_unchanged_between").passed


def test_failing_pair_explains_every_failure():
    report = only_report("""
        a = Query(xs).where(f).to_list()
        a.append(1)
        xs.append(2)
        b = Query(a).select(g).to_list()
    """)
    assert {r.rule for r in report.results if not r.passed} == {
        "consumer_only_filters", "intermediate_not_changed_between",
        "producer_inputs_unchanged_between"}
