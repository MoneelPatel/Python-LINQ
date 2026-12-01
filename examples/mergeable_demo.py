"""Query pairs the analyzer SHOULD report as mergeable.

    python -m merge_analyzer examples/mergeable_demo.py     # analyze (does not run it)
    python examples/mergeable_demo.py                      # run it normally
"""

from dataclasses import dataclass

from pylinq import Query


@dataclass(frozen=True)
class Person:
    name: str
    age: int
    city: str


people = [Person("Ann", 17, "Oslo"), Person("Bob", 34, "Rome"),
          Person("Cara", 25, "Oslo"), Person("Dan", 71, "Rome")]

# 1. The basic case: B only filters A's result. `adults` is used nowhere else,
#    so the merged version can drop it.
adults = Query(people).where(lambda p: p.age >= 18).to_list()
adults_in_oslo = Query(adults).where(lambda p: p.city == "Oslo").to_list()

# 2. A projects with select, so B's filter sees names, not people. The merged
#    query must put B's where AFTER the select.
names = Query(people).where(lambda p: p.age < 60).select(lambda p: p.name).to_list()
short_names = Query(names).where(lambda n: len(n) <= 3).to_list()
print("names:", names)   # `names` is used again here, so its assignment must stay


def count_seniors(population: list[Person], limit: int) -> int:
    # 3. Inside a function, with a different terminal on B.
    seniors = Query(population).where(lambda p: p.age >= limit).to_list()
    return Query(seniors).where(lambda p: p.city == "Rome").count()


print("adults in Oslo:", [p.name for p in adults_in_oslo])
print("short names:", short_names)
print("seniors in Rome:", count_seniors(people, 65))
