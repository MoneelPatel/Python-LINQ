# Python-LINQ

Two things in one project:

1. **`pylinq`**: LINQ-style queries for Python. They are lazy, immutable and chainable.
2. **`merge_analyzer`**: a static analysis that reads Python source **without running it** and reports which pairs of `pylinq` queries can be merged into one. It uses a control-flow graph and reaching definitions.

```python
from pylinq import Query

result = (Query(people)
          .where(lambda p: p.age > 18)
          .select(lambda p: p.name)
          .order_by(lambda n: n)
          .to_list())
```

```text
$ python -m merge_analyzer examples/mergeable_demo.py
[1] MERGEABLE: 'adults' (line 24) -> line 25  [scope: <module>]
    PASS  consumer_only_filters: B only filters (1 where call(s), then to_list())
    PASS  only_producer_definition_reaches: on every path to line 25, 'adults' was last assigned by A (line 24)
    ...
    After:
        adults_in_oslo = Query(people).where(lambda p: p.age >= 18).where(lambda p: p.city == 'Oslo').to_list()
```

No dependencies besides `pytest`. Python 3.11+.

---

## Contents

- [Install, run, test](#install-run-test)
- [Demo script](#demo-script)
- [Part 1: the query library](#part-1-the-query-library)
- [Part 2: the merge analyzer](#part-2-the-merge-analyzer)
- [Architecture](#architecture)
- [How to modify](#how-to-modify)
- [Known limitations](#known-limitations)
- [Project layout](#project-layout)

---

## Install, run, test

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[test]"      # editable install: code edits take effect immediately
```

```bash
python -m pytest -q                                      # all tests
python -m pytest tests/merge_analyzer/test_merge_rules.py -v   # one file, verbose

python examples/library_demo.py                          # tour of the library
python examples/analysis_walkthrough.py                  # each analysis stage, printed
python -m merge_analyzer examples/mergeable_demo.py      # 3 pairs, all mergeable
python -m merge_analyzer examples/not_mergeable_demo.py  # 8 pairs, each refused for a different reason
python -m merge_analyzer FILE.py --json                  # machine-readable output
python -m merge_analyzer FILE.py --show-source           # also print the whole rewritten file
```

The CLI exits with `0` when the analysis ran, and `2` when the file can't be read or isn't valid Python.

---

## Demo script

About 10 minutes in total.

1. **The tests are the feature list** (1 min). Run `python -m pytest -v`. The test names read like a specification.
2. **The library** (3 min). Run `python examples/library_demo.py`. Points to make:
   - In the *Laziness* section, `"query built; nothing has been checked yet"` prints *before* any `checking ...` line.
   - `first()` stops after Bob, and `take(3)` works on an infinite `itertools.count()`.
   - In *Immutability and reuse*, the same query runs twice and gives the same answer.
3. **The analysis, stage by stage** (3 min). Run `python examples/analysis_walkthrough.py`. Walk through the four stages: QueryInfo, CFG, reaching definitions, report. Then **live-edit** `CODE` in that file to delete the `if flag:` block and rerun. The pair becomes mergeable.
4. **The full tool** (3 min).
   - Run `python -m merge_analyzer examples/mergeable_demo.py`. In pair 2, B's `where` goes *after* A's `select`, and `names` is kept because line 31 still uses it.
   - Run `python -m merge_analyzer examples/not_mergeable_demo.py`. Each pair fails a different rule, with a reason.
5. **The correctness proof**. `tests/merge_analyzer/test_equivalence.py` executes the original and the merged program and checks they compute the same values. It also has one test showing that a merge the analyzer *refuses* really would have changed the result.

---

## Part 1: the query library

### Operators

| Category | Operators | File |
|---|---|---|
| Filtering / projection | `where`, `select`, `select_many` | `pylinq/operators/filtering.py` |
| Ordering | `order_by`, `order_by_descending`, `then_by`, `then_by_descending` | `pylinq/operators/ordering.py` |
| Partitioning | `take`, `skip`, `take_while`, `skip_while` | `pylinq/operators/partitioning.py` |
| Set | `distinct`, `union`, `intersect`, `except_` | `pylinq/operators/set_ops.py` |
| Grouping / joining | `group_by` (yields `Grouping(key, items)`), `join` (inner join) | `pylinq/operators/grouping.py` |
| Terminal | `to_list`, `to_dict`, `to_set`, `first`, `first_or_default`, `last`, `single`, `any`, `all`, `count`, `sum`, `min`, `max`, `average`, `aggregate` | `pylinq/operators/terminal.py` |

`except_` has an underscore because `except` is a Python keyword.

### How it works

- **The operators are plain functions.** Each lazy operator is a generator, `(source, *args) -> iterator`. Each terminal is a function, `(source, *args) -> value`. None of them know `Query` exists.
- **`Query` is a thin wrapper** (`pylinq/query.py`). Each method is one line. Lazy methods call `self._chain(operator, *args)`, which returns a **new** `Query` and computes nothing. Terminal methods call the terminal function directly.
- **Laziness.** A `Query` only remembers where its items come from. When a terminal iterates it, each stage pulls items one at a time from the stage before it.
- **Reuse.** A plain generator can only be iterated once. `_Rerunnable` calls the operator again on *every* iteration, so the same `Query` can be run any number of times.
- **Immutability.** No method changes `self`, so `base.where(...)` leaves `base` untouched.
- **`then_by`.** `order_by` returns an `OrderedQuery` (like C#'s `IOrderedEnumerable`). It keeps the unsorted query plus a tuple of `SortKey`s, and `then_by` returns a new `OrderedQuery` with one more key. The sort sorts by the *least* important key first, which works because Python's sort is stable.
- **Errors.** All deliberate errors subclass `PyLinqError` and the closest built-in (`ValueError` / `TypeError`), and say what went wrong. For example: `first() found no matching element`, `single() found more than one matching element`, `to_dict() produced the key 1 more than once`, `Query() needs an iterable source ..., got int`.
- **Choices that match C#:**
  - `sum()` of an empty query is `0`.
  - `min`, `max` and `average` of an empty query raise.
  - `all()` of an empty query is `True`.
  - Set operators keep the order of first appearance.
  - `group_by` keeps the order in which keys first appear.

**Design tradeoff.** Adding an operator touches two files: the function, plus a one-line method on `Query`. A registry with `__getattr__` would make that one file. Explicit methods were chosen instead because then every operator is visible, autocompletes, and supports "go to definition", with no hidden lookup.

---

## Part 2: the merge analyzer

**When two queries can merge.** Query A is assigned to a variable, and query B only *filters* that variable:

```python
adults = Query(people).where(lambda p: p.age >= 18).to_list()      # A (producer)
names  = Query(adults).where(lambda p: p.name < "M").to_list()     # B (consumer)
# merged:
names  = Query(people).where(lambda p: p.age >= 18).where(lambda p: p.name < "M").to_list()
```

**The rules** (`merge_analyzer/merge_rules.py`). A pair is mergeable only if **every** rule passes. Every rule always runs and gives a reason, whether it passes or fails.

| Rule function | Checks | Example failure |
|---|---|---|
| `body_is_fully_modelled` | The CFG modelled every statement in the body | a `try:` block anywhere in the body |
| `consumer_reads_producer_variable` | B is exactly `Query(<A's variable>)` | `Query(low + [50])` |
| `producer_result_can_be_inlined` | A is lazy, or ends in `to_list()` with B running immediately | A ends in `to_set()`; or A uses `to_list()` but B is lazy |
| `consumer_only_filters` | B is only `where` calls (at least one), plus an optional terminal | B uses `select` / `order_by` |
| `only_producer_definition_reaches` | On **every** path to B, the variable was last assigned by A (reaching definitions) | reassigned in an `if`; assigned only inside a loop |
| `intermediate_not_changed_between` | A's variable isn't reassigned or mutated on any path from A to B | `adults.append(x)`, `adults[0] = x`, `shuffle(adults)`, `alias = adults` |
| `producer_inputs_unchanged_between` | Merging makes A's filters run *at B's time*, so A's source, the variables its lambdas read, and any attribute or item they might read must not change in between. Skipped when A is lazy, because then A's timing doesn't change. | `people.append(p)`, `limit = 65`, `people[0].age = 5` |

**Two more behaviours that aren't pass/fail rules:**
- **Other uses of the intermediate.** `other_uses_of_intermediate` finds other lines that read A's variable. The merge is still valid. A's assignment is just kept instead of removed, and the report shows this as a `NOTE`.
- **Projection.** If A has a `select`, B's predicate was written for the *projected* values. The rewriter therefore always appends B's `where`s at the **end** of A's chain, after the select, never beside A's earlier `where`s. This placement is always correct, so no rule is needed.

---

## Architecture

```
                         merge_analyzer/
 ┌───────────┐
 │ file.py   │  cli.py reads the file
 └─────┬─────┘
       │ source text
       ▼
 ┌────────────────────────────────────────────────────────────────────────────┐
 │ analyzer.py (the orchestrator: calls each step in order, prints nothing)   │
 │                                                                            │
 │  ast.parse ──► AST ──► split into scopes: <module>, each function body     │
 │                                │                                           │
 │                  for each body ▼                                           │
 │   query_finder.py   body ──► [QueryInfo, ...]                              │
 │                                │  pair A (assigned to x) with every B      │
 │                                │  whose source reads x  ──► MergeCandidate │
 │   cfg.py            body ──► ControlFlowGraph (one node per statement)     │
 │   dataflow.py       CFG  ──► ReachingDefinitions (+ def-use)               │
 │                                │                                           │
 │   merge_rules.py    candidate + AnalysisContext(body, cfg, reaching,       │
 │                     queries) ──► [RuleResult(rule, passed, reason), ...]   │
 │                     uses mutations.py ("could this statement change x?")   │
 │                                │ if all passed                             │
 │   rewriter.py       source + candidate ──► RewriteResult (before / after)  │
 │                                ▼                                           │
 │                     [MergeReport, ...]                                     │
 └────────────────────────────────┬───────────────────────────────────────────┘
                                  ▼
                     reporter.py ──► text or JSON ──► stdout

 statements.py: shared helpers used by query_finder, cfg, dataflow and mutations
                (which parts of a statement its CFG node evaluates; names read and written)
```

**Data flow in one line:**
source file → AST → `QueryInfo` → CFG → reaching definitions → rules → `MergeReport` → text/JSON.

| Module | Responsibility | Main output |
|---|---|---|
| `query_finder.py` | Recognise `Query(src).op(...)...` chains | `QueryInfo(target, source, operators, terminal, free_variables, ...)` |
| `cfg.py` | Control-flow graph: if/elif/else, while, for, loop-else, break, continue, return, raise, with | `ControlFlowGraph`, `nodes_between(a, b)` |
| `dataflow.py` | Reaching definitions; ENTRY makes an "entry" definition for every variable | `ReachingDefinitions.definitions_reaching(node, var)`, `uses_of(def)` |
| `mutations.py` | Could a statement change the object a name refers to? | reason string or `None` |
| `merge_rules.py` | The rules, `MERGE_RULES`, `evaluate_rules` | `RuleResult` |
| `rewriter.py` | Merged chain and rewritten file (`ast.unparse`) | `RewriteResult` |
| `analyzer.py` | Wires the steps together | `MergeReport` |
| `reporter.py` | Formatting only | text / JSON |
| `cli.py` | Arguments, file reading, exit codes | stdout |

**Key ideas to be able to explain:**

- **One CFG node per statement.** For compound statements, the node is only the *header*: the test of an `if` or `while`, or the target and iterable of a `for`. The body gets its own nodes. `statements.own_parts()` is the single place that defines this, so every analysis agrees.
- **Reaching definitions** uses the textbook equations, iterated until nothing changes:
  `IN[n] = ∪ OUT[pred]`, `OUT[n] = gen[n] ∪ (IN[n] − kill[n])`.
  The **entry definition** is the trick that catches "defined in a loop": if a loop can run zero times, the entry definition reaches B, so rule 3 fails.
- **"Between A and B"** means every CFG node reachable forward from A that can also reach B, without passing back through A. Rules 4 and 5 search exactly this set, so a mutation inside an `if` between A and B is caught, and so is one later in a loop body.

---

## How to modify

### Add a new query operator (example: `reverse`)

1. Write the function in the right category file, e.g. `pylinq/operators/ordering.py`:
   ```python
   def reverse(source: Iterable[T]) -> Iterator[T]:
       """Yield the items in reverse order."""
       yield from reversed(list(source))
   ```
2. Add a one-line method to `Query` in `pylinq/query.py`:
   ```python
   def reverse(self) -> "Query":
       return self._chain(ordering.reverse)
   ```
   For a **terminal** operator, call the function directly instead: `return terminal.my_op(self, ...)`.
3. Add its name to `LAZY_OPERATORS` (or `TERMINAL_OPERATORS`) in `merge_analyzer/query_finder.py`. If you forget, `test_operator_lists_match_the_real_query_class` fails and tells you.
4. Add tests in `tests/pylinq/test_ordering.py`: normal case, empty input, and laziness (using the `tracked` fixture).

### Add a new merge rule

1. Write a function in `merge_analyzer/merge_rules.py`:
   ```python
   def producer_has_no_take(candidate: MergeCandidate, context: AnalysisContext) -> tuple[bool, str]:
       """Example: refuse if A uses take()."""
       if "take" in candidate.producer.operator_names:
           return False, "A uses take(), which we choose not to merge"
       return True, "A does not use take()"
   ```
2. Add **one line** to `MERGE_RULES`. To remove a rule, delete its line.
3. Add a `test_no_merge_...` test in `tests/merge_analyzer/test_merge_rules.py` that asserts `failed_rules(code) == {"producer_has_no_take"}`.

Rules must not assume another rule passed, because all rules always run.

**Tools a rule has access to:**
- `candidate.producer` / `candidate.consumer`: `QueryInfo`
- `context.statements_between(candidate)`
- `context.reaching.definitions_reaching(node_id, name)`
- `context.node_id(query)`
- the helpers in `mutations.py` and `statements.py`

### Support a new control-flow construct in the CFG (example: `try`)

1. In `merge_analyzer/cfg.py`, write `_add_try(self, stmt, incoming) -> list[int]`. It takes the nodes flowing in and returns the nodes that fall through to the next statement. Use `_add_node`, `_add_body` and `_connect`, as `_add_if` and `_add_loop` do.
2. Register it in `_CFGBuilder._handlers()` and remove `ast.Try` from `UNSUPPORTED_STATEMENTS`.
3. In `merge_analyzer/statements.py`, update `own_parts` (what the header node evaluates) and `nested_bodies` (which statement lists belong to it), so the query finder and dataflow see inside it.
4. Add edge tests to `tests/merge_analyzer/test_cfg.py` and a reaching-definitions test to `test_dataflow.py`.

### Other common tweaks

| You want to… | Change |
|---|---|
| Treat a function or method as safe, i.e. it never mutates its argument | add it to `SAFE_FUNCTIONS` / `SAFE_METHODS` in `mutations.py` |
| Change how the report looks | `reporter.py` only |
| Add a CLI flag | `cli.py` (`_parse_arguments`) |
| Recognise queries that start differently, e.g. `from_list(xs)` | `_is_query_constructor` in `query_finder.py` |

---

## Known limitations

The analysis is **conservative**: when it can't prove a merge is safe, it says *not mergeable*. Here is what it deliberately refuses, and what it doesn't model.

**Refused on purpose (could sometimes be safe):**
- Any pair in a body containing `try`, `match`, `async for` or `async with`.
- A with a terminal other than `to_list()`, such as `to_set()` or `count()`.
- A that ends in `to_list()` while B is lazy, because the merge would delay A to an unknown time.
- B with any operator other than `where`, or B with no `where` at all.
- B whose source is an expression (`Query(a + b)`) rather than exactly the variable.
- Calling any method on the variable except `copy/count/index/get/keys/values/items`, or passing it to any function outside `SAFE_FUNCTIONS`. Both are treated as possible mutations.
- `alias = a` or `[a, ...]`, because changes through the alias would be invisible.
- **Any** `obj.attr = ...` or `obj[i] = ...` between A and B, when A uses `to_list()`. It might change an element that A's filter reads.
- A variable mentioned inside **any** nested function, class or lambda in the same body (other than the lambdas passed to query operators). It could be changed whenever that code is called.

**Not modelled (possible false "mergeable"):**
- **Element aliases.** `for p in people: birthday(p)` could mutate elements, but it isn't detected, because only direct attribute and item assignments are seen.
- **Exceptions.** Ordinary statements are assumed to complete normally.
- **Other scopes and modules.** Each function is analyzed on its own. `global` / `nonlocal` writes from *other* functions, and module variables changed by importers, are not seen. A query in a function that reads a module-level query variable is never paired.
- **Unknown code with no arguments,** e.g. `refresh()` mutating a global list. Only functions that are *passed* the variable are treated as suspicious.
- **Side effects inside lambdas.** A predicate with side effects (`lambda p: log.append(p) or ...`) runs a different number of times after merging.

**Other Python features the tool doesn't handle:**
- **Unrecognised queries:**
  - `q.where(...)` on a variable holding a query (only chains starting with `Query(...)` count);
  - queries written inside lambdas;
  - chains that call a method `pylinq` doesn't have.
- **CFG approximations:**
  - Comprehensions are treated as expressions, not loops.
  - `while True:` keeps its "condition false" edge. This only adds paths, so it stays conservative.
- **Rewriter formatting:** the rewriter uses `ast.unparse`, so the rewritten file loses comments and original formatting. The `Before` / `After` snippets in the report are unaffected.

**Library caveat:** a query over a one-shot generator can only be run once. The generator is empty the second time. Lists, tuples, ranges and other `Query` objects can be reused freely.

---

## Project layout

```
pylinq/
    query.py            Query + OrderedQuery (each method is one line)
    errors.py           PyLinqError and subclasses
    operators/          filtering, ordering, partitioning, set_ops, grouping, terminal
merge_analyzer/
    query_finder.py     source -> QueryInfo
    statements.py       shared: names read/written per statement
    cfg.py              control-flow graph
    dataflow.py         reaching definitions, def-use
    mutations.py        "could this statement change x?"
    merge_rules.py      MERGE_RULES
    rewriter.py         merged source
    analyzer.py         orchestrator
    reporter.py         text / JSON
    cli.py, __main__.py python -m merge_analyzer
tests/
    pylinq/             one test file per library module (+ conftest.py: `tracked` fixture)
    merge_analyzer/     one test file per analyzer module + test_equivalence.py
    test_examples.py    every example runs and gives its documented verdicts
examples/
    library_demo.py, analysis_walkthrough.py, mergeable_demo.py, not_mergeable_demo.py
```
