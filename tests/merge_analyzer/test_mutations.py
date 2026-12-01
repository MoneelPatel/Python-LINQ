"""Tests for merge_analyzer/mutations.py."""

import ast
import textwrap

from merge_analyzer.mutations import closures_using, describe_element_mutation, describe_mutation


def stmt(code: str) -> ast.stmt:
    return ast.parse(code).body[0]


def test_mutating_method_call():
    assert "xs.append" in describe_mutation(stmt("xs.append(1)"), "xs")
    assert describe_mutation(stmt("xs.sort()"), "xs") is not None


def test_unknown_method_is_treated_as_mutating():
    assert describe_mutation(stmt("xs.frobnicate()"), "xs") is not None


def test_read_only_method_is_safe():
    assert describe_mutation(stmt("n = xs.count(3)"), "xs") is None


def test_item_and_attribute_assignment():
    assert "xs[0]" in describe_mutation(stmt("xs[0] = 1"), "xs")
    assert describe_mutation(stmt("xs[0].age = 1"), "xs") is not None
    assert describe_mutation(stmt("del xs[0]"), "xs") is not None
    assert describe_mutation(stmt("xs[0] += 1"), "xs") is not None


def test_reading_an_item_is_safe():
    assert describe_mutation(stmt("y = xs[0]"), "xs") is None


def test_passing_to_unknown_function():
    assert "helper" in describe_mutation(stmt("helper(xs)"), "xs")
    assert describe_mutation(stmt("helper(key=xs)"), "xs") is not None
    assert describe_mutation(stmt("helper(*xs)"), "xs") is not None


def test_passing_to_safe_function():
    assert describe_mutation(stmt("print(len(xs), sorted(xs))"), "xs") is None


def test_alias_is_a_possible_mutation():
    assert "another name" in describe_mutation(stmt("ys = xs"), "xs")
    assert describe_mutation(stmt("pair = [xs, 1]"), "xs") is not None


def test_other_variables_do_not_matter():
    assert describe_mutation(stmt("ys.append(xs[0])"), "xs") is None


def test_only_the_if_test_is_checked_not_its_body():
    code = "if flag:\n    xs.append(1)\n"
    assert describe_mutation(stmt(code), "xs") is None


def test_element_mutation():
    assert describe_element_mutation(stmt("p.age = 3")) is not None
    assert describe_element_mutation(stmt("d['k'] = 3")) is not None
    assert describe_element_mutation(stmt("x = 3")) is None


def test_closures_using():
    body = ast.parse(textwrap.dedent("""
        def grow():
            xs.append(1)
        f = lambda: xs
        g = lambda: other
    """)).body
    assert closures_using(body, "xs") == [2, 4]


def test_closures_using_ignores_given_lambdas():
    body = ast.parse("f = lambda: xs").body
    ignored = [node for node in ast.walk(body[0]) if isinstance(node, ast.Lambda)]
    assert closures_using(body, "xs", ignored) == []
