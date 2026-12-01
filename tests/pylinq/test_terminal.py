"""Tests for pylinq/operators/terminal.py: every operator that returns a value."""

import pytest

from pylinq import (
    DuplicateKeyError,
    EmptySequenceError,
    MoreThanOneElementError,
    PyLinqError,
    Query,
)

# ---- Conversions ----


def test_to_list():
    assert Query((1, 2)).to_list() == [1, 2]


def test_to_set():
    assert Query([1, 1, 2]).to_set() == {1, 2}


def test_to_dict_with_key_only():
    assert Query(["a", "bb"]).to_dict(len) == {1: "a", 2: "bb"}


def test_to_dict_with_value_selector():
    assert Query(["a", "bb"]).to_dict(lambda s: s, len) == {"a": 1, "bb": 2}


def test_to_dict_duplicate_key_raises():
    with pytest.raises(DuplicateKeyError, match="key 1"):
        Query(["a", "b"]).to_dict(len)


def test_conversions_on_empty():
    assert Query([]).to_list() == []
    assert Query([]).to_set() == set()
    assert Query([]).to_dict(lambda x: x) == {}

# ---- Single elements ----


def test_first():
    assert Query([5, 6]).first() == 5
    assert Query([5, 6]).first(lambda x: x > 5) == 6


def test_first_on_empty_raises_descriptive_error():
    with pytest.raises(EmptySequenceError, match=r"first\(\) found no matching element"):
        Query([]).first()


def test_first_with_no_match_mentions_predicate():
    with pytest.raises(EmptySequenceError, match=r"first\(predicate\)"):
        Query([1]).first(lambda x: x > 1)


def test_first_or_default():
    assert Query([]).first_or_default() is None
    assert Query([]).first_or_default(default=0) == 0
    assert Query([1, 2]).first_or_default(lambda x: x > 1) == 2
    assert Query([1]).first_or_default(lambda x: x > 1, default=-1) == -1


def test_last():
    assert Query([1, 2, 3]).last() == 3
    assert Query([1, 2, 3]).last(lambda x: x < 3) == 2


def test_last_returns_none_if_that_is_the_last_item():
    assert Query([1, None]).last() is None


def test_last_on_empty_raises():
    with pytest.raises(EmptySequenceError, match=r"last\(\)"):
        Query([]).last()


def test_single():
    assert Query([7]).single() == 7
    assert Query([1, 2, 3]).single(lambda x: x == 2) == 2


def test_single_on_empty_raises():
    with pytest.raises(EmptySequenceError, match=r"single\(\)"):
        Query([]).single()


def test_single_with_many_raises():
    with pytest.raises(MoreThanOneElementError, match="more than one"):
        Query([1, 2]).single()


def test_errors_share_a_base_class_and_builtin_type():
    with pytest.raises(PyLinqError):
        Query([]).first()
    with pytest.raises(ValueError):
        Query([]).first()

# ---- Quantifiers ----


def test_any():
    assert Query([1]).any() is True
    assert Query([]).any() is False
    assert Query([1, 2]).any(lambda x: x > 1) is True
    assert Query([1, 2]).any(lambda x: x > 5) is False


def test_any_stops_at_first_match(tracked):
    source = tracked([1, 2, 3])
    Query(source).any(lambda x: x == 2)
    assert source.pulled == [1, 2]


def test_all():
    assert Query([2, 4]).all(lambda x: x % 2 == 0) is True
    assert Query([2, 3]).all(lambda x: x % 2 == 0) is False


def test_all_on_empty_is_true():
    assert Query([]).all(lambda x: False) is True

# ---- Aggregates ----


def test_count():
    assert Query([1, 2, 3]).count() == 3
    assert Query([1, 2, 3]).count(lambda x: x > 1) == 2
    assert Query([]).count() == 0


def test_sum():
    assert Query([1, 2, 3]).sum() == 6
    assert Query(["a", "bb"]).sum(len) == 3
    assert Query([]).sum() == 0


def test_min_and_max():
    assert Query([3, 1, 2]).min() == 1
    assert Query([3, 1, 2]).max() == 3
    assert Query(["aaa", "b"]).min(len) == 1
    assert Query(["aaa", "b"]).max(len) == 3


def test_min_and_max_on_empty_raise():
    with pytest.raises(EmptySequenceError, match=r"min\(\)"):
        Query([]).min()
    with pytest.raises(EmptySequenceError, match=r"max\(\)"):
        Query([]).max()


def test_average():
    assert Query([1, 2, 3, 4]).average() == 2.5
    assert Query(["a", "bbb"]).average(len) == 2


def test_average_on_empty_raises():
    with pytest.raises(EmptySequenceError, match=r"average\(\)"):
        Query([]).average()


def test_aggregate_without_seed():
    assert Query([1, 2, 3, 4]).aggregate(lambda acc, x: acc * x) == 24


def test_aggregate_with_seed():
    assert Query(["a", "b"]).aggregate(lambda acc, x: acc + x, seed=">") == ">ab"


def test_aggregate_with_none_as_seed():
    assert Query([1]).aggregate(lambda acc, x: (acc, x), seed=None) == (None, 1)


def test_aggregate_empty_with_seed_returns_seed():
    assert Query([]).aggregate(lambda acc, x: acc + x, seed=10) == 10


def test_aggregate_empty_without_seed_raises():
    with pytest.raises(EmptySequenceError, match=r"aggregate\(\)"):
        Query([]).aggregate(lambda acc, x: acc + x)
