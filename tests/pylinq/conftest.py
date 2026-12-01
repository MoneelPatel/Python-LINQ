"""Shared pytest fixtures for the pylinq tests."""

from typing import Any, Callable, Iterator

import pytest


class TrackedSource:
    """An iterable that records every item handed out, to prove laziness."""

    def __init__(self, items: list[Any]) -> None:
        self.items = items
        self.pulled: list[Any] = []

    def __iter__(self) -> Iterator[Any]:
        for item in self.items:
            self.pulled.append(item)
            yield item


@pytest.fixture
def tracked() -> Callable[[list[Any]], TrackedSource]:
    """Usage: source = tracked([1, 2, 3]); ...; assert source.pulled == [1]"""
    return TrackedSource
