"""The Query class: the user-facing, chainable LINQ-style API.

Query contains no query logic. Each method is one line that hands the work
to a function in pylinq/operators/. To add an operator:
  1. write the function in the right pylinq/operators/<category>.py file;
  2. add a one-line method below that calls it (via _chain for lazy
     operators, or directly for terminal ones);
  3. add a test.

How laziness and immutability work:
  - A Query only remembers WHERE its items come from (self._source).
  - A lazy method like where() returns a NEW Query whose source is a
    _Rerunnable: "run filtering.where over the previous query". Nothing is
    computed at that point, and the original Query is untouched.
  - When a terminal method like to_list() iterates the query, each stage
    pulls items from the stage before it, all the way back to the original
    source. Because _Rerunnable creates fresh generators on every iteration,
    the same Query can be run any number of times.
"""

from collections.abc import Iterable as IterableABC
from typing import Any, Callable, Iterable, Iterator, Optional

from pylinq.errors import NotIterableError
from pylinq.operators import filtering, grouping, ordering, partitioning, set_ops, terminal
from pylinq.operators.ordering import SortKey
from pylinq.operators.terminal import NO_SEED


class _Rerunnable:
    """An iterable that calls operator(upstream, *args) each time it is iterated.

    A plain generator can only be iterated once. Wrapping the operator call
    like this is what lets a Query be reused safely.
    """

    def __init__(self, operator: Callable[..., Iterable[Any]], upstream: Iterable[Any],
                 args: tuple[Any, ...]) -> None:
        self._operator = operator
        self._upstream = upstream
        self._args = args

    def __iter__(self) -> Iterator[Any]:
        return iter(self._operator(self._upstream, *self._args))


class Query:
    """A lazy, immutable, chainable query over any iterable."""

    def __init__(self, source: Iterable[Any]) -> None:
        if not isinstance(source, IterableABC):
            raise NotIterableError(
                f"Query() needs an iterable source (list, set, generator, ...), "
                f"got {type(source).__name__}")
        self._source = source

    def __iter__(self) -> Iterator[Any]:
        return iter(self._source)

    def __repr__(self) -> str:
        return f"<Query over {type(self._source).__name__}>"

    def _chain(self, operator: Callable[..., Iterable[Any]], *args: Any) -> "Query":
        """A new Query that will run operator over this one when iterated."""
        return Query(_Rerunnable(operator, self, args))

    # ---- Filtering / projection (pylinq/operators/filtering.py) ----

    def where(self, predicate: Callable[[Any], bool]) -> "Query":
        return self._chain(filtering.where, predicate)

    def select(self, selector: Callable[[Any], Any]) -> "Query":
        return self._chain(filtering.select, selector)

    def select_many(self, selector: Callable[[Any], Iterable[Any]]) -> "Query":
        return self._chain(filtering.select_many, selector)

    # ---- Ordering (pylinq/operators/ordering.py) ----

    def order_by(self, key: Callable[[Any], Any]) -> "OrderedQuery":
        return OrderedQuery(self, (SortKey(key, descending=False),))

    def order_by_descending(self, key: Callable[[Any], Any]) -> "OrderedQuery":
        return OrderedQuery(self, (SortKey(key, descending=True),))

    # ---- Partitioning (pylinq/operators/partitioning.py) ----

    def take(self, count: int) -> "Query":
        return self._chain(partitioning.take, count)

    def skip(self, count: int) -> "Query":
        return self._chain(partitioning.skip, count)

    def take_while(self, predicate: Callable[[Any], bool]) -> "Query":
        return self._chain(partitioning.take_while, predicate)

    def skip_while(self, predicate: Callable[[Any], bool]) -> "Query":
        return self._chain(partitioning.skip_while, predicate)

    # ---- Set operations (pylinq/operators/set_ops.py) ----

    def distinct(self) -> "Query":
        return self._chain(set_ops.distinct)

    def union(self, other: Iterable[Any]) -> "Query":
        return self._chain(set_ops.union, other)

    def intersect(self, other: Iterable[Any]) -> "Query":
        return self._chain(set_ops.intersect, other)

    def except_(self, other: Iterable[Any]) -> "Query":
        return self._chain(set_ops.except_, other)

    # ---- Grouping / joining (pylinq/operators/grouping.py) ----

    def group_by(self, key_selector: Callable[[Any], Any],
                 element_selector: Optional[Callable[[Any], Any]] = None) -> "Query":
        return self._chain(grouping.group_by, key_selector, element_selector)

    def join(self, inner: Iterable[Any], outer_key: Callable[[Any], Any],
             inner_key: Callable[[Any], Any],
             result_selector: Callable[[Any, Any], Any]) -> "Query":
        return self._chain(grouping.join, inner, outer_key, inner_key, result_selector)

    # ---- Terminal operators (pylinq/operators/terminal.py) ----
    # These run the query and return a plain value.

    def to_list(self) -> list[Any]:
        return terminal.to_list(self)

    def to_set(self) -> set[Any]:
        return terminal.to_set(self)

    def to_dict(self, key_selector: Callable[[Any], Any],
                value_selector: Optional[Callable[[Any], Any]] = None) -> dict[Any, Any]:
        return terminal.to_dict(self, key_selector, value_selector)

    def first(self, predicate: Optional[Callable[[Any], bool]] = None) -> Any:
        return terminal.first(self, predicate)

    def first_or_default(self, predicate: Optional[Callable[[Any], bool]] = None,
                         default: Any = None) -> Any:
        return terminal.first_or_default(self, predicate, default)

    def last(self, predicate: Optional[Callable[[Any], bool]] = None) -> Any:
        return terminal.last(self, predicate)

    def single(self, predicate: Optional[Callable[[Any], bool]] = None) -> Any:
        return terminal.single(self, predicate)

    def any(self, predicate: Optional[Callable[[Any], bool]] = None) -> bool:
        return terminal.any(self, predicate)

    def all(self, predicate: Callable[[Any], bool]) -> bool:
        return terminal.all(self, predicate)

    def count(self, predicate: Optional[Callable[[Any], bool]] = None) -> int:
        return terminal.count(self, predicate)

    def sum(self, selector: Optional[Callable[[Any], Any]] = None) -> Any:
        return terminal.sum(self, selector)

    def min(self, selector: Optional[Callable[[Any], Any]] = None) -> Any:
        return terminal.min(self, selector)

    def max(self, selector: Optional[Callable[[Any], Any]] = None) -> Any:
        return terminal.max(self, selector)

    def average(self, selector: Optional[Callable[[Any], Any]] = None) -> float:
        return terminal.average(self, selector)

    def aggregate(self, func: Callable[[Any, Any], Any], seed: Any = NO_SEED) -> Any:
        return terminal.aggregate(self, func, seed)


class OrderedQuery(Query):
    """A Query produced by order_by; it additionally supports then_by.

    This mirrors C#'s IOrderedEnumerable. It keeps the UNSORTED query plus
    the list of sort keys, so then_by can add a secondary key and re-sort
    once with all keys, instead of sorting an already-sorted result.
    """

    def __init__(self, unsorted: Query, sort_keys: tuple[SortKey, ...]) -> None:
        super().__init__(_Rerunnable(ordering.sort_by_keys, unsorted, (sort_keys,)))
        self._unsorted = unsorted
        self._sort_keys = sort_keys

    def then_by(self, key: Callable[[Any], Any]) -> "OrderedQuery":
        return OrderedQuery(self._unsorted, self._sort_keys + (SortKey(key, descending=False),))

    def then_by_descending(self, key: Callable[[Any], Any]) -> "OrderedQuery":
        return OrderedQuery(self._unsorted, self._sort_keys + (SortKey(key, descending=True),))
