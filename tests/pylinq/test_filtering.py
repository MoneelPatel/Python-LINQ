"""Tests for pylinq/operators/filtering.py: where, select, select_many."""

from pylinq import Query
from pylinq.operators import filtering


def test_where_keeps_matching_items():
    assert Query([1, 2, 3, 4]).where(lambda x: x % 2 == 0).to_list() == [2, 4]


def test_where_none_match():
    assert Query([1, 3]).where(lambda x: x % 2 == 0).to_list() == []


def test_where_on_empty():
    assert Query([]).where(lambda x: True).to_list() == []


def test_multiple_wheres_combine_with_and():
    result = Query(range(10)).where(lambda x: x > 2).where(lambda x: x < 6).to_list()
    assert result == [3, 4, 5]


def test_where_is_lazy(tracked):
    source = tracked([1, 2, 3])
    query = Query(source).where(lambda x: x > 0)
    assert source.pulled == []
    query.to_list()
    assert source.pulled == [1, 2, 3]


def test_select_transforms_items():
    assert Query([1, 2]).select(lambda x: x * x).to_list() == [1, 4]


def test_select_on_empty():
    assert Query([]).select(lambda x: x * 2).to_list() == []


def test_select_many_flattens_one_level():
    assert Query([[1, 2], [], [3]]).select_many(lambda xs: xs).to_list() == [1, 2, 3]


def test_select_many_with_selector():
    words = Query(["hi", "yo"]).select_many(lambda w: list(w)).to_list()
    assert words == ["h", "i", "y", "o"]


def test_select_many_on_empty():
    assert Query([]).select_many(lambda xs: xs).to_list() == []


def test_operator_functions_work_without_query():
    assert list(filtering.where([1, 2, 3], lambda x: x > 1)) == [2, 3]
    assert list(filtering.select([1, 2], str)) == ["1", "2"]
