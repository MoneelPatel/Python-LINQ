"""Set operators: distinct, union, intersect, except_.

Like C#'s LINQ, these keep the order in which items first appear, and the
result never contains duplicates. Items must be hashable because a Python
set is used to remember what has been seen.

`except` is a Python keyword, hence the trailing underscore in except_.
"""

from typing import Iterable, Iterator, TypeVar

T = TypeVar("T")


def distinct(source: Iterable[T]) -> Iterator[T]:
    """Yield each item the first time it appears; drop later duplicates."""
    seen: set[T] = set()
    for item in source:
        if item not in seen:
            seen.add(item)
            yield item


def union(first: Iterable[T], second: Iterable[T]) -> Iterator[T]:
    """Yield the distinct items of first, then the distinct new items of second."""
    seen: set[T] = set()
    for source in (first, second):
        for item in source:
            if item not in seen:
                seen.add(item)
                yield item


def intersect(first: Iterable[T], second: Iterable[T]) -> Iterator[T]:
    """Yield the distinct items of first that also appear in second."""
    # second is read only when iteration starts, so the operator stays lazy.
    allowed = set(second)
    for item in distinct(first):
        if item in allowed:
            yield item


def except_(first: Iterable[T], second: Iterable[T]) -> Iterator[T]:
    """Yield the distinct items of first that do NOT appear in second."""
    excluded = set(second)
    for item in distinct(first):
        if item not in excluded:
            yield item
