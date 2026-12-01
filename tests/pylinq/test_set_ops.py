"""Tests for pylinq/operators/set_ops.py: distinct, union, intersect, except_."""

from pylinq import Query


def test_distinct_keeps_first_occurrence_order():
    assert Query([3, 1, 3, 2, 1]).distinct().to_list() == [3, 1, 2]


def test_distinct_on_empty():
    assert Query([]).distinct().to_list() == []


def test_union():
    assert Query([1, 2, 2]).union([2, 3, 1, 4]).to_list() == [1, 2, 3, 4]


def test_union_with_empty():
    assert Query([]).union([1, 1]).to_list() == [1]
    assert Query([1, 1]).union([]).to_list() == [1]


def test_intersect():
    assert Query([1, 2, 3, 2]).intersect([2, 3, 4]).to_list() == [2, 3]


def test_intersect_with_empty():
    assert Query([1, 2]).intersect([]).to_list() == []


def test_except():
    assert Query([1, 2, 3, 1]).except_([2]).to_list() == [1, 3]


def test_except_everything():
    assert Query([1, 2]).except_([1, 2]).to_list() == []


def test_set_ops_accept_another_query():
    evens = Query(range(6)).where(lambda x: x % 2 == 0)
    assert Query([0, 1, 2, 3]).intersect(evens).to_list() == [0, 2]


def test_other_sequence_is_read_lazily(tracked):
    other = tracked([2])
    query = Query([1, 2]).except_(other)
    assert other.pulled == []
    assert query.to_list() == [1]
