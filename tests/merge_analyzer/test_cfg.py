"""Tests for merge_analyzer/cfg.py.

Most tests compare edges by LABEL ("if x > 0" -> "y = 1") rather than by
node id, so they read like the code being analyzed.
"""

import ast
import textwrap

import pytest

from merge_analyzer.cfg import ControlFlowGraph, build_cfg


def cfg_of(code: str) -> ControlFlowGraph:
    return build_cfg(ast.parse(textwrap.dedent(code)).body)


def edges(cfg: ControlFlowGraph) -> set[tuple[str, str]]:
    return {(node.label, cfg.nodes[s].label) for node in cfg.nodes.values() for s in node.successors}


def node_at_line(cfg: ControlFlowGraph, lineno: int) -> int:
    [node_id] = [n.id for n in cfg.nodes.values() if n.lineno == lineno]
    return node_id


def labels(cfg: ControlFlowGraph, node_ids: set[int]) -> set[str]:
    return {cfg.nodes[n].label for n in node_ids}


def test_straight_line_code():
    cfg = cfg_of("a = 1\nb = 2\n")
    assert edges(cfg) == {("ENTRY", "a = 1"), ("a = 1", "b = 2"), ("b = 2", "EXIT")}


def test_empty_body():
    assert edges(cfg_of("")) == {("ENTRY", "EXIT")}


def test_if_else_branches_and_joins():
    cfg = cfg_of("""
        if x:
            a = 1
        else:
            a = 2
        b = a
    """)
    assert {("if x", "a = 1"), ("if x", "a = 2"), ("a = 1", "b = a"), ("a = 2", "b = a")} <= edges(cfg)
    assert ("if x", "b = a") not in edges(cfg)


def test_if_without_else_can_skip_body():
    cfg = cfg_of("""
        if x:
            a = 1
        b = 2
    """)
    assert {("if x", "a = 1"), ("if x", "b = 2"), ("a = 1", "b = 2")} <= edges(cfg)


def test_elif_chain():
    cfg = cfg_of("""
        if x:
            a = 1
        elif y:
            a = 2
        b = 3
    """)
    assert {("if x", "if y"), ("if y", "a = 2"), ("if y", "b = 3"), ("a = 1", "b = 3")} <= edges(cfg)


def test_while_loop_has_back_edge_and_exit_edge():
    cfg = cfg_of("""
        while x:
            a = 1
        b = 2
    """)
    assert {("while x", "a = 1"), ("a = 1", "while x"), ("while x", "b = 2")} <= edges(cfg)


def test_for_loop_has_back_edge_and_exit_edge():
    cfg = cfg_of("""
        for x in xs:
            a = x
        b = 2
    """)
    assert {("for x in xs", "a = x"), ("a = x", "for x in xs"), ("for x in xs", "b = 2")} <= edges(cfg)


def test_break_jumps_past_the_loop():
    cfg = cfg_of("""
        for x in xs:
            if x:
                break
            a = x
        b = 2
    """)
    assert ("break", "b = 2") in edges(cfg)
    assert ("break", "a = x") not in edges(cfg)
    assert ("break", "for x in xs") not in edges(cfg)


def test_continue_jumps_to_loop_header():
    cfg = cfg_of("""
        while x:
            if y:
                continue
            a = 1
    """)
    assert ("continue", "while x") in edges(cfg)
    assert ("continue", "a = 1") not in edges(cfg)


def test_break_only_leaves_innermost_loop():
    cfg = cfg_of("""
        for x in xs:
            for y in ys:
                break
            a = 1
    """)
    assert ("break", "a = 1") in edges(cfg)


def test_loop_else_runs_only_without_break():
    cfg = cfg_of("""
        for x in xs:
            if x:
                break
        else:
            a = 1
        b = 2
    """)
    assert {("for x in xs", "a = 1"), ("a = 1", "b = 2"), ("break", "b = 2")} <= edges(cfg)
    assert ("break", "a = 1") not in edges(cfg)


def test_return_goes_to_exit_and_following_code_is_unreachable():
    cfg = cfg_of("""
        a = 1
        return a
        b = 2
    """)
    assert ("return a", "EXIT") in edges(cfg)
    assert cfg.nodes[node_at_line(cfg, 4)].predecessors == []


def test_raise_goes_to_exit():
    assert ("raise ValueError()", "EXIT") in edges(cfg_of("raise ValueError()"))


def test_with_runs_its_body():
    cfg = cfg_of("""
        with open(p) as f:
            a = 1
        b = 2
    """)
    assert {("with open(p) as f", "a = 1"), ("a = 1", "b = 2")} <= edges(cfg)


def test_nested_function_is_one_node_and_body_is_not_in_cfg():
    cfg = cfg_of("""
        def helper():
            inner = 1
        a = 2
    """)
    assert edges(cfg) == {("ENTRY", "def helper"), ("def helper", "a = 2"), ("a = 2", "EXIT")}


def test_try_is_recorded_as_unsupported():
    cfg = cfg_of("""
        try:
            a = 1
        except ValueError:
            a = 2
    """)
    assert len(cfg.unsupported) == 1
    assert ("ENTRY", "<unsupported: Try>") in edges(cfg)


def test_supported_code_has_no_unsupported_statements():
    assert cfg_of("for x in xs:\n    pass\n").unsupported == []


def test_break_outside_loop_is_an_error():
    with pytest.raises(SyntaxError, match="outside loop"):
        build_cfg([ast.Break(lineno=1, col_offset=0)])


def test_node_for_finds_statement():
    body = ast.parse("a = 1\nb = 2\n").body
    cfg = build_cfg(body)
    assert cfg.node_for(body[1]).label == "b = 2"


def test_describe_lists_every_node():
    text = cfg_of("a = 1\n").describe()
    assert "ENTRY" in text and "a = 1" in text and "EXIT" in text

# ---- nodes_between ----


def test_nodes_between_straight_line():
    cfg = cfg_of("a = 1\nb = 2\nc = 3\n")
    assert labels(cfg, cfg.nodes_between(node_at_line(cfg, 1), node_at_line(cfg, 3))) == {"b = 2"}


def test_nodes_between_includes_both_branches():
    cfg = cfg_of("""
        a = 1
        if x:
            y = 1
        else:
            y = 2
        b = 2
    """)
    between = cfg.nodes_between(node_at_line(cfg, 2), node_at_line(cfg, 7))
    assert labels(cfg, between) == {"if x", "y = 1", "y = 2"}


def test_nodes_between_excludes_code_not_on_a_path():
    cfg = cfg_of("""
        z = 0
        a = 1
        b = 2
    """)
    assert cfg.nodes_between(node_at_line(cfg, 3), node_at_line(cfg, 4)) == set()


def test_nodes_between_inside_a_loop_includes_rest_of_loop():
    cfg = cfg_of("""
        a = 1
        for x in xs:
            b = x
            y = 2
    """)
    # From `a = 1` to `b = x`, b may run several times, so the loop body counts as "between".
    between = cfg.nodes_between(node_at_line(cfg, 2), node_at_line(cfg, 4))
    assert labels(cfg, between) == {"for x in xs", "b = x", "y = 2"}


def test_nodes_between_does_not_go_back_through_start():
    cfg = cfg_of("""
        for x in xs:
            a = x
            m = 1
            b = a
    """)
    between = cfg.nodes_between(node_at_line(cfg, 3), node_at_line(cfg, 5))
    assert labels(cfg, between) == {"m = 1"}
