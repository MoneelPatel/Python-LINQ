"""Tests for merge_analyzer/query_finder.py."""

import ast
import textwrap

from pylinq import OrderedQuery, Query

from merge_analyzer.query_finder import LAZY_OPERATORS, TERMINAL_OPERATORS, find_queries


def queries_in(code: str):
    return find_queries(ast.parse(textwrap.dedent(code)).body)


def test_finds_simple_assigned_query():
    [query] = queries_in("adults = Query(people).where(lambda p: p.age > 18).to_list()")
    assert query.target == "adults"
    assert query.source_name == "people"
    assert query.operator_names == ["where"]
    assert query.terminal_name == "to_list"
    assert query.lineno == 1


def test_operators_listed_in_order():
    [query] = queries_in("r = Query(xs).where(f).select(g).order_by(h).then_by(k).take(3)")
    assert query.operator_names == ["where", "select", "order_by", "then_by", "take"]


def test_lazy_query_has_no_terminal():
    [query] = queries_in("q = Query(xs).where(f)")
    assert query.terminal is None


def test_query_with_no_operators():
    [query] = queries_in("q = Query(xs)")
    assert query.operator_names == []
    assert query.terminal is None


def test_pylinq_dot_query_is_recognised():
    [query] = queries_in("q = pylinq.Query(xs).where(f)")
    assert query.source_name == "xs"


def test_whole_chain_is_found_once_not_once_per_link():
    assert len(queries_in("r = Query(xs).where(f).where(g).to_list()")) == 1


def test_query_not_directly_assigned_has_no_target():
    queries = queries_in("""
        print(Query(xs).count())
        result = len(Query(ys).to_list())
    """)
    assert [q.target for q in queries] == [None, None]


def test_returned_query_is_found():
    function = ast.parse("def f():\n    return Query(xs).to_list()\n").body[0]
    [query] = find_queries(function.body)
    assert query.target is None
    assert isinstance(query.statement, ast.Return)


def test_annotated_assignment_has_target():
    [query] = queries_in("names: list = Query(xs).to_list()")
    assert query.target == "names"


def test_complex_source_records_all_names():
    [query] = queries_in("q = Query(left + get_right(n))")
    assert query.source_name is None
    assert query.source_names == {"left", "get_right", "n"}


def test_free_variables_exclude_lambda_parameters():
    [query] = queries_in("q = Query(xs).where(lambda p: p.age > limit).select(lambda p: p.name)")
    assert query.free_variables == {"limit"}


def test_free_variables_include_named_functions_and_plain_arguments():
    [query] = queries_in("q = Query(xs).where(is_adult).take(n)")
    assert query.free_variables == {"is_adult", "n"}


def test_queries_inside_if_and_loops_are_found():
    queries = queries_in("""
        if flag:
            a = Query(xs).to_list()
        for x in xs:
            b = Query(ys).to_list()
    """)
    assert [q.target for q in queries] == ["a", "b"]


def test_queries_inside_nested_functions_are_not_part_of_this_body():
    assert queries_in("def f():\n    a = Query(xs).to_list()\n") == []


def test_queries_inside_lambdas_are_ignored():
    assert queries_in("make = lambda: Query(xs).to_list()") == []


def test_unknown_method_breaks_the_chain():
    [query] = queries_in("r = Query(xs).where(f).frobnicate()")
    # Only the valid inner part is a query, and it is not what `r` is assigned.
    assert query.operator_names == ["where"]
    assert query.target is None


def test_terminal_in_the_middle_ends_the_query():
    # `.where` on a plain list is not a pylinq call, so only Query(xs).to_list() is a query.
    [query] = queries_in("r = Query(xs).to_list().where(f)")
    assert query.terminal_name == "to_list"
    assert query.target is None


def test_other_calls_are_not_queries():
    assert queries_in("r = Other(xs).where(f).to_list()") == []
    assert queries_in("r = xs.where(f)") == []


def test_query_with_wrong_number_of_arguments_is_ignored():
    assert queries_in("r = Query(a, b).where(f)") == []


def test_code_property_shows_the_chain():
    [query] = queries_in("r = Query(xs).where(lambda x: x > 1)")
    assert query.code == "Query(xs).where(lambda x: x > 1)"


def test_operator_lists_match_the_real_query_class():
    real_methods = {name for cls in (Query, OrderedQuery) for name in vars(cls)
                    if not name.startswith("_")}
    assert LAZY_OPERATORS | TERMINAL_OPERATORS == real_methods
    assert not LAZY_OPERATORS & TERMINAL_OPERATORS
