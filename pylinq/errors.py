"""Exception types raised by pylinq.

Every error the library raises on purpose is a subclass of PyLinqError, so
callers can catch all of them with one `except PyLinqError`. Each subclass
also inherits from the closest built-in exception (ValueError / TypeError)
so code that already expects those keeps working.
"""


class PyLinqError(Exception):
    """Base class for all errors raised deliberately by pylinq."""


class EmptySequenceError(PyLinqError, ValueError):
    """An operator needed at least one element but found none."""


class MoreThanOneElementError(PyLinqError, ValueError):
    """single() found more than one matching element."""


class DuplicateKeyError(PyLinqError, ValueError):
    """to_dict() produced the same key twice."""


class NotIterableError(PyLinqError, TypeError):
    """Query() was given something that cannot be iterated."""
