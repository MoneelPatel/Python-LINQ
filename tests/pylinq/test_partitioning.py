"""Tests for pylinq/operators/partitioning.py: take, skip, take_while, skip_while."""

import itertools

from pylinq import Query


def test_take():
    assert Query([1, 2, 3]).take(2).to_list() == [1, 2]


def test_take_more_than_available():
    assert Query([1, 2]).take(5).to_list() == [1, 2]


def test_take_zero_or_negative():
    assert Query([1, 2]).take(0).to_list() == []
    assert Query([1, 2]).take(-1).to_list() == []


def test_take_does_not_pull_extra_items(tracked):
    source = tracked([1, 2, 3, 4])
    Query(source).take(2).to_list()
    assert source.pulled == [1, 2]


def test_take_on_infinite_source():
    assert Query(itertools.count(5)).take(3).to_list() == [5, 6, 7]


def test_skip():
    assert Query([1, 2, 3]).skip(1).to_list() == [2, 3]


def test_skip_more_than_available():
    assert Query([1, 2]).skip(5).to_list() == []


def test_skip_zero_or_negative():
    assert Query([1, 2]).skip(0).to_list() == [1, 2]
    assert Query([1, 2]).skip(-3).to_list() == [1, 2]


def test_take_while_stops_at_first_failure():
    assert Query([1, 2, 5, 1]).take_while(lambda x: x < 3).to_list() == [1, 2]


def test_take_while_on_empty():
    assert Query([]).take_while(lambda x: True).to_list() == []


def test_take_while_stops_pulling(tracked):
    source = tracked([1, 5, 1, 1])
    Query(source).take_while(lambda x: x < 3).to_list()
    assert source.pulled == [1, 5]


def test_skip_while_skips_only_leading_items():
    assert Query([1, 2, 5, 1]).skip_while(lambda x: x < 3).to_list() == [5, 1]


def test_skip_while_all_match():
    assert Query([1, 2]).skip_while(lambda x: True).to_list() == []


def test_paging_with_skip_and_take():
    assert Query(range(10)).skip(4).take(3).to_list() == [4, 5, 6]
