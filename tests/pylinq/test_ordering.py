"""Tests for ordering: order_by, order_by_descending, then_by, then_by_descending."""

import pytest

from pylinq import OrderedQuery, Query

PEOPLE = [("Bob", 30), ("Ann", 25), ("Cid", 25), ("Dee", 30), ("Eve", 20)]


def test_order_by_ascending():
    assert Query([3, 1, 2]).order_by(lambda x: x).to_list() == [1, 2, 3]


def test_order_by_descending():
    assert Query([3, 1, 2]).order_by_descending(lambda x: x).to_list() == [3, 2, 1]


def test_order_by_on_empty():
    assert Query([]).order_by(lambda x: x).to_list() == []


def test_order_by_is_stable():
    result = Query(PEOPLE).order_by(lambda p: p[1]).to_list()
    assert result == [("Eve", 20), ("Ann", 25), ("Cid", 25), ("Bob", 30), ("Dee", 30)]


def test_order_by_descending_is_stable():
    result = Query(PEOPLE).order_by_descending(lambda p: p[1]).to_list()
    assert result == [("Bob", 30), ("Dee", 30), ("Ann", 25), ("Cid", 25), ("Eve", 20)]


def test_then_by_breaks_ties():
    result = Query(PEOPLE).order_by(lambda p: p[1]).then_by_descending(lambda p: p[0]).to_list()
    assert result == [("Eve", 20), ("Cid", 25), ("Ann", 25), ("Dee", 30), ("Bob", 30)]


def test_then_by_does_not_override_primary_key():
    result = Query(PEOPLE).order_by_descending(lambda p: p[1]).then_by(lambda p: p[0]).to_list()
    assert [p[1] for p in result] == [30, 30, 25, 25, 20]
    assert result[0] == ("Bob", 30)


def test_three_levels_of_ordering():
    rows = [(1, "b", 2), (1, "a", 9), (1, "a", 1), (0, "z", 0)]
    result = (Query(rows).order_by(lambda r: r[0]).then_by(lambda r: r[1])
              .then_by(lambda r: r[2]).to_list())
    assert result == [(0, "z", 0), (1, "a", 1), (1, "a", 9), (1, "b", 2)]


def test_then_by_does_not_mutate_the_ordered_query():
    by_age = Query(PEOPLE).order_by(lambda p: p[1])
    by_age.then_by_descending(lambda p: p[0])
    assert by_age.to_list()[1] == ("Ann", 25)


def test_order_by_returns_ordered_query():
    assert isinstance(Query([1]).order_by(lambda x: x), OrderedQuery)


def test_then_by_only_exists_after_order_by():
    with pytest.raises(AttributeError):
        Query([1]).then_by(lambda x: x)


def test_order_by_is_lazy(tracked):
    source = tracked([2, 1])
    query = Query(source).order_by(lambda x: x)
    assert source.pulled == []
    assert query.to_list() == [1, 2]


def test_chaining_after_order_by():
    assert Query([3, 1, 2]).order_by(lambda x: x).where(lambda x: x > 1).to_list() == [2, 3]
