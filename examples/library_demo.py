"""A tour of the pylinq library. Run from the project root:

    python examples/library_demo.py
"""

import itertools
from dataclasses import dataclass

from pylinq import EmptySequenceError, Query


@dataclass(frozen=True)
class Person:
    name: str
    age: int
    city: str


PEOPLE = [
    Person("Ann", 17, "Oslo"), Person("Bob", 34, "Rome"), Person("Cara", 25, "Oslo"),
    Person("Dan", 71, "Rome"), Person("Eve", 19, "Lima"), Person("Finn", 45, "Oslo"),
]
CITIES = [("Oslo", "Norway"), ("Rome", "Italy"), ("Lima", "Peru")]


def show(title: str, value: object) -> None:
    print(f"{title:<34} {value}")


def basics() -> None:
    print("== Filtering, projection, ordering ==")
    adult_names = (Query(PEOPLE)
                   .where(lambda p: p.age >= 18)
                   .select(lambda p: p.name)
                   .order_by(lambda name: name)
                   .to_list())
    show("adult names, sorted:", adult_names)
    by_city_then_age = (Query(PEOPLE).order_by(lambda p: p.city)
                        .then_by_descending(lambda p: p.age)
                        .select(lambda p: f"{p.city}/{p.name}").to_list())
    show("by city, then oldest first:", by_city_then_age)
    show("letters in all names:", Query(PEOPLE).select_many(lambda p: p.name.lower()).distinct().count())


def laziness() -> None:
    print("\n== Laziness ==")
    query = Query(PEOPLE).where(lambda p: print(f"   checking {p.name}") or p.age > 30)
    print("query built; nothing has been checked yet")
    show("first person over 30:", query.first().name)
    show("first 3 multiples of 7 (infinite):",
         Query(itertools.count(1)).where(lambda n: n % 7 == 0).take(3).to_list())


def reuse() -> None:
    print("\n== Immutability and reuse ==")
    everyone = Query(PEOPLE)
    oslo = everyone.where(lambda p: p.city == "Oslo")
    show("everyone (unchanged):", everyone.count())
    show("Oslo, run once:", oslo.select(lambda p: p.name).to_list())
    show("Oslo, run again:", oslo.select(lambda p: p.name).to_list())


def grouping_and_joining() -> None:
    print("\n== Grouping, joining, set operations ==")
    groups = Query(PEOPLE).group_by(lambda p: p.city, lambda p: p.name).to_list()
    show("names per city:", {g.key: g.items for g in groups})
    countries = Query(PEOPLE).join(CITIES, lambda p: p.city, lambda c: c[0],
                                   lambda p, c: (p.name, c[1])).take(3).to_list()
    show("first 3 people with country:", countries)
    show("union / intersect / except:", (Query([1, 2, 3]).union([3, 4]).to_list(),
                                         Query([1, 2, 3]).intersect([2, 3, 4]).to_list(),
                                         Query([1, 2, 3]).except_([2]).to_list()))


def aggregates() -> None:
    print("\n== Terminal operators ==")
    ages = Query(PEOPLE).select(lambda p: p.age)
    show("count / sum / min / max:", (ages.count(), ages.sum(), ages.min(), ages.max()))
    show("average age:", round(ages.average(), 1))
    show("any over 70? all over 10?", (ages.any(lambda a: a > 70), ages.all(lambda a: a > 10)))
    show("oldest via aggregate:", Query(PEOPLE).aggregate(lambda a, b: a if a.age >= b.age else b).name)
    show("name -> age dict:", Query(PEOPLE).take(2).to_dict(lambda p: p.name, lambda p: p.age))
    try:
        Query(PEOPLE).where(lambda p: p.age > 100).first()
    except EmptySequenceError as error:
        show("error message:", error)


if __name__ == "__main__":
    basics()
    laziness()
    reuse()
    grouping_and_joining()
    aggregates()
