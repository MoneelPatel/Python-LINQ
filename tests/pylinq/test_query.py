"""Tests for the Query class itself: laziness, immutability, reuse, errors."""

import itertools
from dataclasses import dataclass

import pytest

from pylinq import NotIterableError, Query


@dataclass
class Person:
    name: str
    age: int


PEOPLE = [Person("Cara", 30), Person("Ann", 17), Person("Bob", 25)]


def test_readme_example_chain():
    result = (Query(PEOPLE)
              .where(lambda p: p.age > 18)
              .select(lambda p: p.name)
              .order_by(lambda n: n)
              .to_list())
    assert result == ["Bob", "Cara"]


def test_building_a_query_does_not_touch_the_source(tracked):
    source = tracked([1, 2, 3])
    Query(source).where(lambda x: x > 1).select(lambda x: x * 10)
    assert source.pulled == []


def test_operators_are_not_called_until_terminal():
    calls = []
    query = Query([1, 2, 3]).where(lambda x: calls.append(x) or True)
    assert calls == []
    query.to_list()
    assert calls == [1, 2, 3]


def test_first_pulls_only_as_many_items_as_needed(tracked):
    source = tracked([1, 2, 3, 4])
    assert Query(source).where(lambda x: x > 1).first() == 2
    assert source.pulled == [1, 2]


def test_works_on_infinite_iterables():
    assert Query(itertools.count()).where(lambda x: x % 2 == 0).take(3).to_list() == [0, 2, 4]


def test_chaining_does_not_mutate_original():
    base = Query([1, 2, 3, 4])
    evens = base.where(lambda x: x % 2 == 0)
    assert base.to_list() == [1, 2, 3, 4]
    assert evens.to_list() == [2, 4]


def test_one_query_can_branch_into_two():
    base = Query([1, 2, 3, 4])
    small = base.where(lambda x: x < 3)
    large = base.where(lambda x: x >= 3)
    assert small.to_list() == [1, 2]
    assert large.to_list() == [3, 4]


def test_query_can_be_run_twice():
    query = Query([3, 1, 2]).select(lambda x: x * 2).order_by(lambda x: x)
    assert query.to_list() == [2, 4, 6]
    assert query.to_list() == [2, 4, 6]


def test_query_sees_later_changes_to_source_list():
    # Lazy evaluation means the source is read when the query RUNS, not when built.
    numbers = [1, 2]
    query = Query(numbers).select(lambda x: x * 10)
    numbers.append(3)
    assert query.to_list() == [10, 20, 30]


def test_query_is_iterable():
    assert [x for x in Query([1, 2]).select(lambda x: x + 1)] == [2, 3]


def test_query_accepts_other_iterables():
    assert Query((3, 1)).to_list() == [3, 1]
    assert Query("ab").to_list() == ["a", "b"]
    assert Query(range(3)).to_list() == [0, 1, 2]
    assert Query({"k": 1}).to_list() == ["k"]
    assert Query(x for x in [1, 2]).to_list() == [1, 2]


def test_query_of_a_query():
    assert Query(Query([1, 2]).select(lambda x: -x)).to_list() == [-1, -2]


def test_non_iterable_source_gives_clear_error():
    with pytest.raises(NotIterableError, match="got int"):
        Query(42)


def test_unknown_operator_raises_attribute_error():
    with pytest.raises(AttributeError):
        Query([1]).wherre(lambda x: True)
