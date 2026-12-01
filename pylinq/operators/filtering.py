"""Filtering and projection operators: where, select, select_many.

These are lazy: each one is a generator, so no item is processed until the
final query is iterated by a terminal operator.
"""

from typing import Callable, Iterable, Iterator, TypeVar

T = TypeVar("T")
U = TypeVar("U")


def where(source: Iterable[T], predicate: Callable[[T], bool]) -> Iterator[T]:
    """Yield only the items for which predicate(item) is true."""
    for item in source:
        if predicate(item):
            yield item


def select(source: Iterable[T], selector: Callable[[T], U]) -> Iterator[U]:
    """Yield selector(item) for every item."""
    for item in source:
        yield selector(item)


def select_many(source: Iterable[T], selector: Callable[[T], Iterable[U]]) -> Iterator[U]:
    """Yield every element of selector(item), flattening one level of nesting."""
    for item in source:
        for inner_item in selector(item):
            yield inner_item
