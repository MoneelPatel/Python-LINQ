"""Run the original and the merged program and check they compute the same thing.

This is the end-to-end proof that the rewrite is correct: for every
snippet, the analyzer must say "mergeable", and executing the rewritten
source must give the consumer variable the same value as the original.
"""

import textwrap

import pytest

from merge_analyzer.analyzer import analyze_source

PRELUDE = textwrap.dedent("""
    from dataclasses import dataclass
    from pylinq import Query

    @dataclass(frozen=True)
    class Person:
        name: str
        age: int
        city: str

    people = [Person("Ann", 17, "Oslo"), Person("Bob", 34, "Rome"), Person("Cara", 25, "Oslo"),
              Person("Dan", 71, "Rome"), Person("Eve", 19, "Lima"), Person("Finn", 45, "Oslo")]
""")

# (name, code, variable to compare)
CASES = [
    ("simple", """
        adults = Query(people).where(lambda p: p.age >= 18).to_list()
        result = Query(adults).where(lambda p: p.city == "Oslo").to_list()
     """, "result"),
    ("multiple_wheres", """
        adults = Query(people).where(lambda p: p.age >= 18).where(lambda p: p.age < 70).to_list()
        result = Query(adults).where(lambda p: p.city != "Lima").where(lambda p: "a" in p.name).to_list()
     """, "result"),
    ("producer_has_select", """
        names = Query(people).where(lambda p: p.age >= 18).select(lambda p: p.name.upper()).to_list()
        result = Query(names).where(lambda n: n.startswith("E") or len(n) == 3).to_list()
     """, "result"),
    ("producer_has_order_and_take", """
        oldest = Query(people).order_by_descending(lambda p: p.age).take(3).to_list()
        result = Query(oldest).where(lambda p: p.city == "Rome").to_list()
     """, "result"),
    ("consumer_counts", """
        adults = Query(people).where(lambda p: p.age >= 18).to_list()
        result = Query(adults).where(lambda p: p.city == "Oslo").count()
     """, "result"),
    ("lazy_producer", """
        adults = Query(people).where(lambda p: p.age >= 18)
        result = Query(adults).where(lambda p: p.age > 40).to_list()
     """, "result"),
    ("intermediate_kept", """
        adults = Query(people).where(lambda p: p.age >= 18).to_list()
        result = Query(adults).where(lambda p: p.age > 40).to_list()
        total = len(adults)
     """, "result"),
    ("inside_function", """
        def run(source, limit):
            adults = Query(source).where(lambda p: p.age >= limit).to_list()
            return Query(adults).where(lambda p: p.city == "Rome").to_list()
        result = run(people, 18)
     """, "result"),
]


def run(source: str) -> dict:
    namespace: dict = {}
    exec(compile(source, "<test>", "exec"), namespace)
    return namespace


@pytest.mark.parametrize("name, code, variable", CASES, ids=[case[0] for case in CASES])
def test_merged_code_gives_same_result(name, code, variable):
    original = PRELUDE + textwrap.dedent(code)
    reports = [r for r in analyze_source(original) if r.mergeable]
    assert reports, f"{name}: expected at least one mergeable pair"
    for report in reports:
        merged = report.rewrite.new_source
        # Compare reprs: each exec defines its own Person class, and instances of two
        # different (if identical-looking) classes never compare equal.
        assert repr(run(merged)[variable]) == repr(run(original)[variable])
        assert report.rewrite.merged_query in merged


def test_unsafe_merge_would_have_changed_the_result():
    # Sanity check that the rules matter: doing this merge by hand gives a different answer,
    # and the analyzer refuses it.
    original = PRELUDE + textwrap.dedent("""
        adults = Query(people).where(lambda p: p.age >= 18).to_list()
        people.append(Person("Zed", 50, "Oslo"))
        result = Query(adults).where(lambda p: p.city == "Oslo").to_list()
    """)
    hand_merged = original.replace(
        "result = Query(adults)", "result = Query(people).where(lambda p: p.age >= 18)")
    assert repr(run(original)["result"]) != repr(run(hand_merged)["result"])
    assert not any(r.mergeable for r in analyze_source(original))
