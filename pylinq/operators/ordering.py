"""Ordering: the sorting logic behind order_by, order_by_descending and then_by.

A query's ordering is described by a tuple of SortKey objects, primary key
first. order_by starts the tuple; then_by appends to it (see OrderedQuery in
query.py). sort_by_keys does the actual sorting.

Sorting has to see every item before yielding the first one, so this is the
one place where a whole stage is buffered in memory. It still runs only when
the query is iterated, so the query as a whole stays lazy.
"""

from dataclasses import dataclass
from typing import Any, Callable, Iterable, Iterator


@dataclass(frozen=True)
class SortKey:
    """One level of ordering: which key to sort by, and in which direction."""

    key: Callable[[Any], Any]
    descending: bool = False


def sort_by_keys(source: Iterable[Any], sort_keys: tuple[SortKey, ...]) -> Iterator[Any]:
    """Yield the items of source sorted by every SortKey, primary key first."""
    items = list(source)
    # Python's sort is stable, so sorting by the LEAST important key first and
    # the primary key last gives a correct multi-key sort. reverse=True also
    # keeps equal items in their original order, so descending keys work too.
    for sort_key in reversed(sort_keys):
        items.sort(key=sort_key.key, reverse=sort_key.descending)
    yield from items
