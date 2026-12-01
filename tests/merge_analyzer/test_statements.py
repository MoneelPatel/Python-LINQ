"""Tests for merge_analyzer/statements.py: own parts and names read/written."""

import ast
import textwrap

from merge_analyzer.statements import (
    iter_statements,
    names_read,
    names_written,
    own_parts,
    statement_reads,
)


def first_statement(code: str) -> ast.stmt:
    return ast.parse(textwrap.dedent(code)).body[0]


def test_if_node_owns_only_its_test():
    stmt = first_statement("if x > 0:\n    y = 1\n")
    assert own_parts(stmt) == [stmt.test]
    assert statement_reads(stmt) == {"x"}
    assert names_written(stmt) == set()


def test_for_node_reads_iterable_and_writes_target():
    stmt = first_statement("for k, v in pairs:\n    total = v\n")
    assert statement_reads(stmt) == {"pairs"}
    assert names_written(stmt) == {"k", "v"}


def test_assignment_reads_right_and_writes_left():
    stmt = first_statement("a, b = f(x), y")
    assert statement_reads(stmt) == {"f", "x", "y"}
    assert names_written(stmt) == {"a", "b"}


def test_augmented_assignment_reads_and_writes():
    stmt = first_statement("total += 1")
    assert statement_reads(stmt) == {"total"}
    assert names_written(stmt) == {"total"}


def test_item_assignment_is_not_a_rebinding():
    stmt = first_statement("items[0] = 5")
    assert names_written(stmt) == set()
    assert statement_reads(stmt) == {"items"}


def test_lambda_parameters_are_not_reads():
    expr = ast.parse("lambda p: p.age > limit", mode="eval").body
    assert names_read(expr) == {"limit"}


def test_comprehension_variables_are_not_reads_or_writes():
    stmt = first_statement("ys = [x * k for x in xs if x]")
    assert statement_reads(stmt) == {"k", "xs"}
    assert names_written(stmt) == {"ys"}


def test_walrus_writes():
    stmt = first_statement("if (n := len(xs)) > 3:\n    pass\n")
    assert names_written(stmt) == {"n"}


def test_def_import_and_del_write_names():
    assert names_written(first_statement("def helper():\n    inner = 1\n")) == {"helper"}
    assert names_written(first_statement("import os.path")) == {"os"}
    assert names_written(first_statement("from a import b as c")) == {"c"}
    assert names_written(first_statement("del x")) == {"x"}


def test_iter_statements_enters_blocks_but_not_functions():
    body = ast.parse(textwrap.dedent("""
        a = 1
        if a:
            b = 2
        def f():
            c = 3
    """)).body
    lines = [stmt.lineno for stmt in iter_statements(body)]
    assert lines == [2, 3, 4, 5]
