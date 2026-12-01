"""Partitioning operators: take, skip, take_while, skip_while.

All are lazy generators. take and take_while stop pulling from the source as
soon as they are done, so they work on infinite iterables.
"""

from typing import Callable, Iterable, Iterator, TypeVar

T = TypeVar("T")


def take(source: Iterable[T], count: int) -> Iterator[T]:
    """Yield the first `count` items (none if count <= 0)."""
    if count <= 0:
        return
    taken = 0
    for item in source:
        yield item
        taken += 1
        # Check after yielding so we never pull one item too many from source.
        if taken == count:
            return


def skip(source: Iterable[T], count: int) -> Iterator[T]:
    """Yield every item except the first `count`."""
    skipped = 0
    for item in source:
        if skipped < count:
            skipped += 1
            continue
        yield item


def take_while(source: Iterable[T], predicate: Callable[[T], bool]) -> Iterator[T]:
    """Yield items until predicate is false for the first time, then stop."""
    for item in source:
        if not predicate(item):
            return
        yield item


def skip_while(source: Iterable[T], predicate: Callable[[T], bool]) -> Iterator[T]:
    """Skip items while predicate is true, then yield everything after that."""
    still_skipping = True
    for item in source:
        if still_skipping and predicate(item):
            continue
        still_skipping = False
        yield item
