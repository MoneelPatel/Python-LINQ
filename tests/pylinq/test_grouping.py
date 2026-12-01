"""Tests for pylinq/operators/grouping.py: group_by and join."""

from pylinq import Grouping, Query

WORDS = ["apple", "bob", "avocado", "cat", "banana"]


def test_group_by_keeps_first_seen_key_order():
    groups = Query(WORDS).group_by(lambda w: w[0]).to_list()
    assert [g.key for g in groups] == ["a", "b", "c"]
    assert groups[0].items == ["apple", "avocado"]


def test_group_by_with_element_selector():
    groups = Query(WORDS).group_by(lambda w: w[0], len).to_list()
    assert groups[1] == Grouping("b", [3, 6])


def test_group_by_on_empty():
    assert Query([]).group_by(lambda x: x).to_list() == []


def test_grouping_is_iterable_and_has_length():
    group = Grouping("k", [1, 2])
    assert list(group) == [1, 2]
    assert len(group) == 2


def test_group_by_then_select_counts():
    counts = Query(WORDS).group_by(lambda w: w[0]).select(lambda g: (g.key, len(g))).to_dict(
        lambda pair: pair[0], lambda pair: pair[1])
    assert counts == {"a": 2, "b": 2, "c": 1}


def test_group_by_is_lazy(tracked):
    source = tracked([1, 2])
    query = Query(source).group_by(lambda x: x % 2)
    assert source.pulled == []
    assert len(query.to_list()) == 2


PEOPLE = [(1, "Ann"), (2, "Bob"), (3, "Cid")]
PETS = [("Rex", 1), ("Tom", 2), ("Fin", 1), ("Zed", 9)]


def test_join_matches_pairs_in_outer_order():
    result = Query(PEOPLE).join(PETS, lambda p: p[0], lambda pet: pet[1],
                                lambda p, pet: (p[1], pet[0])).to_list()
    assert result == [("Ann", "Rex"), ("Ann", "Fin"), ("Bob", "Tom")]


def test_join_with_no_matches():
    result = Query(PEOPLE).join([], lambda p: p[0], lambda x: x, lambda p, x: p).to_list()
    assert result == []


def test_join_on_empty_outer():
    assert Query([]).join(PETS, lambda p: p, lambda x: x, lambda p, x: p).to_list() == []
