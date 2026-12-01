"""Tests for merge_analyzer/dataflow.py (reaching definitions and def-use)."""

import ast
import textwrap

from merge_analyzer.cfg import build_cfg
from merge_analyzer.dataflow import ReachingDefinitions, compute_reaching_definitions


def analyze(code: str) -> ReachingDefinitions:
    return compute_reaching_definitions(build_cfg(ast.parse(textwrap.dedent(code)).body))


def node_at_line(result: ReachingDefinitions, lineno: int) -> int:
    [node_id] = [n.id for n in result.cfg.nodes.values() if n.lineno == lineno]
    return node_id


def reaching_lines(result: ReachingDefinitions, lineno: int, variable: str) -> set[int]:
    """Line numbers of the definitions of variable reaching the given line (0 = entry)."""
    defs = result.definitions_reaching(node_at_line(result, lineno), variable)
    return {d.lineno for d in defs}


def test_single_definition_reaches_use():
    result = analyze("""
        a = 1
        b = a
    """)
    assert reaching_lines(result, 3, "a") == {2}


def test_redefinition_kills_earlier_definition():
    result = analyze("""
        a = 1
        a = 2
        b = a
    """)
    assert reaching_lines(result, 4, "a") == {3}


def test_variable_never_assigned_has_only_entry_definition():
    result = analyze("b = a")
    assert reaching_lines(result, 1, "a") == {0}
    [definition] = result.definitions_reaching(node_at_line(result, 1), "a")
    assert definition.from_entry


def test_both_branches_define():
    result = analyze("""
        if x:
            a = 1
        else:
            a = 2
        b = a
    """)
    assert reaching_lines(result, 6, "a") == {3, 5}


def test_definition_in_one_branch_lets_entry_definition_through():
    result = analyze("""
        a = 0
        if x:
            a = 1
        b = a
    """)
    assert reaching_lines(result, 5, "a") == {2, 4}


def test_reassignment_in_a_branch():
    result = analyze("""
        a = 1
        if x:
            a = 2
        b = a
    """)
    assert reaching_lines(result, 5, "a") == {2, 4}


def test_definition_inside_loop_may_not_happen():
    result = analyze("""
        for x in xs:
            a = x
        b = a
    """)
    # Zero iterations: `a` was never assigned, so the entry definition reaches too.
    assert reaching_lines(result, 4, "a") == {0, 3}


def test_definition_at_end_of_loop_reaches_top_of_next_iteration():
    result = analyze("""
        a = 0
        while x:
            b = a
            a = 1
    """)
    assert reaching_lines(result, 4, "a") == {2, 5}


def test_use_on_right_sees_old_definition():
    result = analyze("""
        a = 1
        a = a + 1
    """)
    assert reaching_lines(result, 3, "a") == {2}


def test_for_target_is_a_definition():
    result = analyze("""
        x = 0
        for x in xs:
            y = x
    """)
    assert reaching_lines(result, 4, "x") == {3}


def test_definition_after_return_does_not_reach():
    result = analyze("""
        a = 1
        if x:
            a = 2
            return
        b = a
    """)
    assert reaching_lines(result, 6, "a") == {2}


def test_break_carries_definition_out_of_loop():
    result = analyze("""
        a = 0
        for x in xs:
            a = 1
            break
        b = a
    """)
    assert reaching_lines(result, 6, "a") == {2, 4}


def test_uses_of_definition():
    result = analyze("""
        a = 1
        b = a
        c = a + b
        a = 2
        d = a
    """)
    first_a = result.definition_at(node_at_line(result, 2), "a")
    used_at = {result.cfg.nodes[n].lineno for n in result.uses_of(first_a)}
    assert used_at == {3, 4}


def test_lambda_parameter_is_not_a_use():
    result = analyze("""
        p = 1
        f = lambda p: p + k
    """)
    assert result.uses_at[node_at_line(result, 3)] == {"k"}


def test_del_kills_definition():
    result = analyze("""
        a = 1
        del a
        b = a
    """)
    assert reaching_lines(result, 4, "a") == {3}


def test_definition_describe():
    result = analyze("a = 1\nb = a\n")
    [definition] = result.definitions_reaching(node_at_line(result, 2), "a")
    assert definition.describe() == "'a' assigned on line 1"
