"""Find pylinq query chains in Python source code, without running it.

A query is a chain of method calls that starts with `Query(<source>)`:

    adults = Query(people).where(lambda p: p.age > 18).to_list()
             ^^^^^^^^^^^^^ ^^^^^^^^^^^^^^^^^^^^^^^^^^^^ ^^^^^^^^^
             constructor    operator                     terminal

`pylinq.Query(...)` is recognised too. Each chain becomes a QueryInfo, a
plain record of the facts the merge rules need. Nothing here decides whether
anything can be merged; that is merge_rules.py's job.

What is NOT recognised (deliberately, to keep this simple and conservative):
  - chains that call a method pylinq does not have (e.g. `.foo()`);
  - queries that don't start with Query(...), e.g. `q.where(...)` on a
    variable `q` that holds a query;
  - queries written inside a lambda (they run later, not where they appear).
"""

import ast
from dataclasses import dataclass
from typing import Iterator, Optional

from merge_analyzer.statements import iter_statements, names_read, own_parts

# Keep these two sets in sync with the methods on pylinq.Query / OrderedQuery.
# (tests/merge_analyzer/test_query_finder.py checks that they match.)
LAZY_OPERATORS = frozenset({
    "where", "select", "select_many",
    "order_by", "order_by_descending", "then_by", "then_by_descending",
    "take", "skip", "take_while", "skip_while",
    "distinct", "union", "intersect", "except_",
    "group_by", "join",
})
TERMINAL_OPERATORS = frozenset({
    "to_list", "to_dict", "to_set",
    "first", "first_or_default", "last", "single",
    "any", "all", "count", "sum", "min", "max", "average", "aggregate",
})


@dataclass(frozen=True)
class OperatorCall:
    """One `.name(args...)` link in a query chain."""

    name: str
    node: ast.Call     # the call node, so the rewriter can reuse its arguments
    lineno: int


@dataclass(frozen=True)
class QueryInfo:
    """Everything the merge analysis needs to know about one query chain."""

    target: Optional[str]                # variable it is assigned to, if `x = <query>`
    source: ast.expr                     # the expression inside Query(...)
    source_name: Optional[str]           # set when source is a plain variable name
    source_names: frozenset[str]         # every variable the source expression reads
    operators: tuple[OperatorCall, ...]  # lazy operators, in order
    terminal: Optional[OperatorCall]     # final to_list()/count()/..., or None if lazy
    free_variables: frozenset[str]       # variables read by the operators' arguments
    node: ast.Call                       # the outermost call of the whole chain
    statement: ast.stmt                  # the statement containing the chain
    lineno: int

    @property
    def operator_names(self) -> list[str]:
        return [op.name for op in self.operators]

    @property
    def terminal_name(self) -> Optional[str]:
        return self.terminal.name if self.terminal else None

    @property
    def code(self) -> str:
        """The chain as source text, e.g. 'Query(xs).where(lambda x: x > 1)'."""
        return ast.unparse(self.node)


def find_queries(body: list[ast.stmt]) -> list[QueryInfo]:
    """Every query chain in body (not inside nested functions/classes), in source order."""
    queries: list[QueryInfo] = []
    for stmt in iter_statements(body):
        queries.extend(find_queries_in_statement(stmt))
    return queries


def find_queries_in_statement(stmt: ast.stmt) -> list[QueryInfo]:
    """Every query chain evaluated by stmt's own node."""
    queries: list[QueryInfo] = []
    claimed: set[int] = set()   # ids of calls that already belong to a found chain
    for part in own_parts(stmt):
        for call in _calls_outside_lambdas(part):
            if id(call) in claimed:
                continue
            links = _chain_links(call)
            if links is not None:
                claimed.update(id(link) for link in links)
                queries.append(_build_query_info(links, stmt))
    return queries


def _calls_outside_lambdas(node: ast.AST) -> Iterator[ast.Call]:
    """All Call nodes under node, outermost first, skipping lambda bodies."""
    to_visit = [node]
    while to_visit:
        current = to_visit.pop(0)
        if isinstance(current, ast.Lambda):
            continue
        if isinstance(current, ast.Call):
            yield current
        to_visit.extend(ast.iter_child_nodes(current))


def _chain_links(call: ast.Call) -> Optional[list[ast.Call]]:
    """[Query(...), .op1(...), .op2(...), ...] if call is a valid query chain, else None."""
    links: list[ast.Call] = []
    node: ast.expr = call
    while not _is_query_constructor(node):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
            return None
        links.append(node)
        node = node.func.value
    links.append(node)
    links.reverse()
    return links if _operator_names_are_valid(links[1:]) else None


def _is_query_constructor(node: ast.expr) -> bool:
    """True for `Query(x)` or `something.Query(x)` with exactly one argument."""
    if not isinstance(node, ast.Call) or len(node.args) != 1 or node.keywords:
        return False
    func = node.func
    return (isinstance(func, ast.Name) and func.id == "Query") or \
           (isinstance(func, ast.Attribute) and func.attr == "Query")


def _operator_names_are_valid(operator_calls: list[ast.Call]) -> bool:
    """Every name is a pylinq operator, and a terminal may only appear last."""
    names = [call.func.attr for call in operator_calls]  # type: ignore[attr-defined]
    for position, name in enumerate(names):
        is_last = position == len(names) - 1
        if name in TERMINAL_OPERATORS and not is_last:
            return False
        if name not in LAZY_OPERATORS and name not in TERMINAL_OPERATORS:
            return False
    return True


def _build_query_info(links: list[ast.Call], stmt: ast.stmt) -> QueryInfo:
    constructor, operator_calls = links[0], links[1:]
    operators = [OperatorCall(call.func.attr, call, call.lineno)  # type: ignore[attr-defined]
                 for call in operator_calls]
    terminal = operators.pop() if operators and operators[-1].name in TERMINAL_OPERATORS else None
    source = constructor.args[0]
    outermost = links[-1]
    return QueryInfo(
        target=_assigned_name(stmt, outermost),
        source=source,
        source_name=source.id if isinstance(source, ast.Name) else None,
        source_names=frozenset(names_read(source)),
        operators=tuple(operators),
        terminal=terminal,
        free_variables=frozenset(_names_read_by_arguments(operator_calls)),
        node=outermost,
        statement=stmt,
        lineno=outermost.lineno,
    )


def _assigned_name(stmt: ast.stmt, chain: ast.Call) -> Optional[str]:
    """'x' if stmt is exactly `x = <chain>` (or `x: T = <chain>`), else None."""
    if isinstance(stmt, ast.Assign) and stmt.value is chain and len(stmt.targets) == 1:
        target = stmt.targets[0]
    elif isinstance(stmt, ast.AnnAssign) and stmt.value is chain:
        target = stmt.target
    else:
        return None
    return target.id if isinstance(target, ast.Name) else None


def _names_read_by_arguments(operator_calls: list[ast.Call]) -> set[str]:
    names: set[str] = set()
    for call in operator_calls:
        for argument in [*call.args, *call.keywords]:
            names |= names_read(argument)
    return names
