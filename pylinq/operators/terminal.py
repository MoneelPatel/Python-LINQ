"""Terminal operators: the operators that actually run a query.

Calling any of these iterates the whole pipeline and returns a plain value
(a list, a number, a single element, ...). Everything else in pylinq only
describes work; these functions do it.

Several functions here share names with Python built-ins (sum, min, max,
any, all). Inside this module we therefore call the real ones explicitly as
builtins.sum etc., so it is always clear which one is meant.
"""

import builtins
from typing import Any, Callable, Iterable, Optional

from pylinq.errors import DuplicateKeyError, EmptySequenceError, MoreThanOneElementError
from pylinq.operators.filtering import select, where

Predicate = Optional[Callable[[Any], bool]]
Selector = Optional[Callable[[Any], Any]]

# Marks "no argument given" for aggregate's seed, since None is a valid seed.
NO_SEED = object()


def _matching(source: Iterable[Any], predicate: Predicate) -> Iterable[Any]:
    """The items of source that satisfy predicate (all items if predicate is None)."""
    return source if predicate is None else where(source, predicate)


def _selected(source: Iterable[Any], selector: Selector) -> Iterable[Any]:
    """selector applied to every item of source (the items themselves if None)."""
    return source if selector is None else select(source, selector)


def _describe(operator_name: str, predicate: Predicate) -> str:
    """Error-message prefix, e.g. 'first()' or 'first(predicate)'."""
    return f"{operator_name}(predicate)" if predicate else f"{operator_name}()"


# ---- Conversions -----------------------------------------------------------

def to_list(source: Iterable[Any]) -> list[Any]:
    """Run the query and return the results as a list."""
    return list(source)


def to_set(source: Iterable[Any]) -> set[Any]:
    """Run the query and return the results as a set."""
    return set(source)


def to_dict(source: Iterable[Any], key_selector: Callable[[Any], Any],
            value_selector: Selector = None) -> dict[Any, Any]:
    """Build a dict of key_selector(item) -> value_selector(item) (or the item).

    Raises DuplicateKeyError if two items produce the same key, because
    silently keeping only the last one would hide a bug in the caller's data.
    """
    result: dict[Any, Any] = {}
    for item in source:
        key = key_selector(item)
        if key in result:
            raise DuplicateKeyError(f"to_dict() produced the key {key!r} more than once")
        result[key] = value_selector(item) if value_selector else item
    return result


# ---- Single elements -------------------------------------------------------

def first(source: Iterable[Any], predicate: Predicate = None) -> Any:
    """The first (matching) item. Raises EmptySequenceError if there is none."""
    for item in _matching(source, predicate):
        return item
    raise EmptySequenceError(f"{_describe('first', predicate)} found no matching element")


def first_or_default(source: Iterable[Any], predicate: Predicate = None,
                     default: Any = None) -> Any:
    """The first (matching) item, or `default` if there is none."""
    for item in _matching(source, predicate):
        return item
    return default


def last(source: Iterable[Any], predicate: Predicate = None) -> Any:
    """The last (matching) item. Raises EmptySequenceError if there is none."""
    found = False
    result = None
    for item in _matching(source, predicate):
        found = True
        result = item
    if not found:
        raise EmptySequenceError(f"{_describe('last', predicate)} found no matching element")
    return result


def single(source: Iterable[Any], predicate: Predicate = None) -> Any:
    """The only (matching) item. Raises if there are zero or several."""
    matches = iter(_matching(source, predicate))
    sentinel = object()
    result = next(matches, sentinel)
    if result is sentinel:
        raise EmptySequenceError(f"{_describe('single', predicate)} found no matching element")
    if next(matches, sentinel) is not sentinel:
        raise MoreThanOneElementError(
            f"{_describe('single', predicate)} found more than one matching element")
    return result


# ---- Quantifiers -----------------------------------------------------------

def any(source: Iterable[Any], predicate: Predicate = None) -> bool:
    """True if any item matches (or, with no predicate, if there is any item)."""
    for _ in _matching(source, predicate):
        return True
    return False


def all(source: Iterable[Any], predicate: Callable[[Any], bool]) -> bool:
    """True if every item matches predicate (True for an empty query)."""
    return builtins.all(predicate(item) for item in source)


# ---- Aggregates ------------------------------------------------------------

def count(source: Iterable[Any], predicate: Predicate = None) -> int:
    """How many (matching) items there are."""
    return builtins.sum(1 for _ in _matching(source, predicate))


def sum(source: Iterable[Any], selector: Selector = None) -> Any:
    """Sum of the (selected) items. An empty query sums to 0, as in C#."""
    return builtins.sum(_selected(source, selector))


def min(source: Iterable[Any], selector: Selector = None) -> Any:
    """Smallest (selected) item. Raises EmptySequenceError on an empty query."""
    values = list(_selected(source, selector))
    if not values:
        raise EmptySequenceError("min() was called on an empty query")
    return builtins.min(values)


def max(source: Iterable[Any], selector: Selector = None) -> Any:
    """Largest (selected) item. Raises EmptySequenceError on an empty query."""
    values = list(_selected(source, selector))
    if not values:
        raise EmptySequenceError("max() was called on an empty query")
    return builtins.max(values)


def average(source: Iterable[Any], selector: Selector = None) -> float:
    """Mean of the (selected) items. Raises EmptySequenceError on an empty query."""
    values = list(_selected(source, selector))
    if not values:
        raise EmptySequenceError("average() was called on an empty query")
    return builtins.sum(values) / len(values)


def aggregate(source: Iterable[Any], func: Callable[[Any, Any], Any],
              seed: Any = NO_SEED) -> Any:
    """Fold the items with func(accumulator, item), like functools.reduce.

    Without a seed, the first item is the starting accumulator, and an empty
    query raises EmptySequenceError (there is nothing to start from).
    """
    items = iter(source)
    if seed is NO_SEED:
        seed = next(items, NO_SEED)
        if seed is NO_SEED:
            raise EmptySequenceError("aggregate() without a seed was called on an empty query")
    accumulator = seed
    for item in items:
        accumulator = func(accumulator, item)
    return accumulator
