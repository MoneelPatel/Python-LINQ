"""Grouping and joining operators: group_by and join.

group_by yields Grouping objects (a key plus the items with that key), in
the order each key is first seen. join is an inner join, like C#'s
Enumerable.Join: one result per matching (outer, inner) pair.
"""

from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Iterator, Optional


@dataclass(frozen=True)
class Grouping:
    """A key and the list of items that share it. Iterating yields the items."""

    key: Any
    items: list[Any] = field(default_factory=list)

    def __iter__(self) -> Iterator[Any]:
        return iter(self.items)

    def __len__(self) -> int:
        return len(self.items)


def group_by(
    source: Iterable[Any],
    key_selector: Callable[[Any], Any],
    element_selector: Optional[Callable[[Any], Any]] = None,
) -> Iterator[Grouping]:
    """Group items by key_selector(item); optionally transform each item first."""
    # dicts keep insertion order, which gives "order of first appearance".
    groups: dict[Any, list[Any]] = {}
    for item in source:
        element = element_selector(item) if element_selector else item
        groups.setdefault(key_selector(item), []).append(element)
    for key, items in groups.items():
        yield Grouping(key, items)


def join(
    outer: Iterable[Any],
    inner: Iterable[Any],
    outer_key: Callable[[Any], Any],
    inner_key: Callable[[Any], Any],
    result_selector: Callable[[Any, Any], Any],
) -> Iterator[Any]:
    """Yield result_selector(o, i) for every pair where outer_key(o) == inner_key(i)."""
    # Index inner once so the join is O(len(outer) + len(inner)), not a nested loop.
    inner_by_key: dict[Any, list[Any]] = {}
    for inner_item in inner:
        inner_by_key.setdefault(inner_key(inner_item), []).append(inner_item)
    for outer_item in outer:
        for inner_item in inner_by_key.get(outer_key(outer_item), []):
            yield result_selector(outer_item, inner_item)
