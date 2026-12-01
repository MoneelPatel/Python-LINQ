"""pylinq: LINQ-style, lazy, immutable queries for Python iterables.

    from pylinq import Query
    names = Query(people).where(lambda p: p.age > 18).select(lambda p: p.name).to_list()

See query.py for how the pieces fit together.
"""

from pylinq.errors import (
    DuplicateKeyError,
    EmptySequenceError,
    MoreThanOneElementError,
    NotIterableError,
    PyLinqError,
)
from pylinq.operators.grouping import Grouping
from pylinq.query import OrderedQuery, Query

__all__ = [
    "Query",
    "OrderedQuery",
    "Grouping",
    "PyLinqError",
    "EmptySequenceError",
    "MoreThanOneElementError",
    "DuplicateKeyError",
    "NotIterableError",
]
