"""Build a control-flow graph (CFG) for one body of code (a module or a function).

Design: ONE NODE PER STATEMENT, plus special ENTRY and EXIT nodes. A compound
statement (if / while / for / with) gets a node for its header, e.g. the test
of an `if`; the statements in its body get their own nodes. An edge A -> B
means "B can run right after A". This is simpler than grouping statements
into basic blocks, and the analyses built on top work the same way.

Supported:   simple statements, if/elif/else, while (+else), for (+else),
             break, continue, return, raise, with, nested def/class
             (as a single node; their bodies are separate scopes).

NOT modelled (listed in UNSUPPORTED_STATEMENTS and recorded in
`cfg.unsupported` so callers can refuse to trust the result):
             try/except/finally, match, async for, async with.
Also not modelled: exceptions raised by ordinary statements (we assume each
statement completes normally), and `while True:` is not special-cased, so
the CFG includes an extra "loop condition false" path. Both only ADD paths,
which keeps the analysis conservative.

To support a new statement type: write an `_add_<kind>` method below and
register it in `_CFGBuilder._handlers`.
"""

import ast
from dataclasses import dataclass, field
from typing import Callable, Iterable, Optional

UNSUPPORTED_STATEMENTS = (ast.Try, ast.TryStar, ast.Match, ast.AsyncFor, ast.AsyncWith)

ENTRY_LABEL = "ENTRY"
EXIT_LABEL = "EXIT"


@dataclass
class CFGNode:
    id: int
    statement: Optional[ast.stmt]   # None for ENTRY and EXIT
    label: str                      # short readable text, e.g. "if x > 0"
    successors: list[int] = field(default_factory=list)
    predecessors: list[int] = field(default_factory=list)

    @property
    def lineno(self) -> int:
        return self.statement.lineno if self.statement else 0


@dataclass
class ControlFlowGraph:
    nodes: dict[int, CFGNode]
    entry_id: int
    exit_id: int
    unsupported: list[ast.stmt]     # statements we could not model (see module docstring)

    def node_for(self, statement: ast.stmt) -> CFGNode:
        """The node that represents statement."""
        for node in self.nodes.values():
            if node.statement is statement:
                return node
        raise KeyError(f"statement on line {statement.lineno} is not in this CFG")

    def nodes_between(self, start_id: int, end_id: int) -> set[int]:
        """Nodes that can run after start and before end, on some path start -> end.

        Paths that go back through `start` are cut off there, because running
        start again starts a fresh "between" window. `end` itself is included
        only if it can run more than once between start and a later end (a loop).
        """
        after_start = _walk(self.nodes[start_id].successors, self._successors, blocked=start_id)
        before_end = _walk(self.nodes[end_id].predecessors, self._predecessors, blocked=start_id)
        return after_start & before_end

    def describe(self) -> str:
        """Human-readable listing, handy for debugging and demos."""
        lines = []
        for node in self.nodes.values():
            targets = ", ".join(str(s) for s in node.successors) or "-"
            lines.append(f"[{node.id}] line {node.lineno}: {node.label}  ->  {targets}")
        return "\n".join(lines)

    def _successors(self, node_id: int) -> list[int]:
        return self.nodes[node_id].successors

    def _predecessors(self, node_id: int) -> list[int]:
        return self.nodes[node_id].predecessors


def build_cfg(body: list[ast.stmt]) -> ControlFlowGraph:
    """Build the CFG for a list of statements (a module or function body)."""
    return _CFGBuilder().build(body)


def _walk(start: Iterable[int], neighbours: Callable[[int], list[int]], blocked: int) -> set[int]:
    """Every node reachable from start via neighbours, never entering `blocked`."""
    seen: set[int] = set()
    to_visit = [n for n in start if n != blocked]
    while to_visit:
        node_id = to_visit.pop()
        if node_id in seen:
            continue
        seen.add(node_id)
        to_visit.extend(n for n in neighbours(node_id) if n != blocked)
    return seen


@dataclass
class _Loop:
    """Book-keeping for the loop we are currently inside, for break/continue."""

    header_id: int
    break_ids: list[int] = field(default_factory=list)


class _CFGBuilder:
    """Builds a ControlFlowGraph one statement at a time.

    Each _add_* method takes the ids of the nodes that flow INTO the
    statement and returns the ids of the nodes that flow OUT of it (to the
    next statement). An empty list means control never falls through, as
    after return/break/continue.
    """

    def __init__(self) -> None:
        self.nodes: dict[int, CFGNode] = {}
        self.unsupported: list[ast.stmt] = []
        self.loops: list[_Loop] = []
        self.entry_id = self._new_node(None, ENTRY_LABEL)
        self.exit_id = self._new_node(None, EXIT_LABEL)

    def _handlers(self) -> dict[type, Callable[[ast.stmt, list[int]], list[int]]]:
        return {
            ast.If: self._add_if,
            ast.While: self._add_loop,
            ast.For: self._add_loop,
            ast.With: self._add_with,
            ast.Break: self._add_break,
            ast.Continue: self._add_continue,
            ast.Return: self._add_exit_statement,
            ast.Raise: self._add_exit_statement,
        }

    def build(self, body: list[ast.stmt]) -> ControlFlowGraph:
        last_ids = self._add_body(body, [self.entry_id])
        self._connect(last_ids, self.exit_id)
        return ControlFlowGraph(self.nodes, self.entry_id, self.exit_id, self.unsupported)

    def _add_body(self, body: list[ast.stmt], incoming: list[int]) -> list[int]:
        for stmt in body:
            incoming = self._add_statement(stmt, incoming)
        return incoming

    def _add_statement(self, stmt: ast.stmt, incoming: list[int]) -> list[int]:
        if isinstance(stmt, UNSUPPORTED_STATEMENTS):
            self.unsupported.append(stmt)
        handler = self._handlers().get(type(stmt), self._add_simple)
        return handler(stmt, incoming)

    # ---- one method per kind of statement ----

    def _add_simple(self, stmt: ast.stmt, incoming: list[int]) -> list[int]:
        """Assignments, expressions, def/class, and unsupported statements as a black box."""
        return [self._add_node(stmt, incoming)]

    def _add_if(self, stmt: ast.If, incoming: list[int]) -> list[int]:
        header = self._add_node(stmt, incoming)
        then_exits = self._add_body(stmt.body, [header])
        # With no else branch, "condition false" goes straight to the next statement.
        else_exits = self._add_body(stmt.orelse, [header]) if stmt.orelse else [header]
        return then_exits + else_exits

    def _add_loop(self, stmt: ast.While | ast.For, incoming: list[int]) -> list[int]:
        header = self._add_node(stmt, incoming)
        loop = _Loop(header)
        self.loops.append(loop)
        body_exits = self._add_body(stmt.body, [header])
        self.loops.pop()
        self._connect(body_exits, header)          # end of body jumps back to the header
        # The else block runs when the loop ends normally (not via break).
        normal_exits = self._add_body(stmt.orelse, [header]) if stmt.orelse else [header]
        return normal_exits + loop.break_ids

    def _add_with(self, stmt: ast.With, incoming: list[int]) -> list[int]:
        header = self._add_node(stmt, incoming)
        return self._add_body(stmt.body, [header])

    def _add_break(self, stmt: ast.Break, incoming: list[int]) -> list[int]:
        node = self._add_node(stmt, incoming)
        self._current_loop(stmt).break_ids.append(node)
        return []

    def _add_continue(self, stmt: ast.Continue, incoming: list[int]) -> list[int]:
        node = self._add_node(stmt, incoming)
        self._connect([node], self._current_loop(stmt).header_id)
        return []

    def _add_exit_statement(self, stmt: ast.stmt, incoming: list[int]) -> list[int]:
        """return / raise: control leaves this body."""
        node = self._add_node(stmt, incoming)
        self._connect([node], self.exit_id)
        return []

    # ---- helpers ----

    def _current_loop(self, stmt: ast.stmt) -> _Loop:
        if not self.loops:
            raise SyntaxError(f"'{type(stmt).__name__.lower()}' outside loop on line {stmt.lineno}")
        return self.loops[-1]

    def _add_node(self, stmt: ast.stmt, incoming: list[int]) -> int:
        node_id = self._new_node(stmt, _label(stmt))
        self._connect(incoming, node_id)
        return node_id

    def _new_node(self, stmt: Optional[ast.stmt], label: str) -> int:
        node_id = len(self.nodes)
        self.nodes[node_id] = CFGNode(node_id, stmt, label)
        return node_id

    def _connect(self, sources: list[int], target: int) -> None:
        for source in sources:
            if target not in self.nodes[source].successors:
                self.nodes[source].successors.append(target)
                self.nodes[target].predecessors.append(source)


def _label(stmt: ast.stmt) -> str:
    """Short, readable text for a node: the header of compound statements."""
    if isinstance(stmt, (ast.If, ast.While)):
        keyword = "if" if isinstance(stmt, ast.If) else "while"
        return f"{keyword} {ast.unparse(stmt.test)}"
    if isinstance(stmt, ast.For):
        return f"for {ast.unparse(stmt.target)} in {ast.unparse(stmt.iter)}"
    if isinstance(stmt, ast.With):
        return "with " + ", ".join(ast.unparse(item) for item in stmt.items)
    if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        keyword = "class" if isinstance(stmt, ast.ClassDef) else "def"
        return f"{keyword} {stmt.name}"
    if isinstance(stmt, UNSUPPORTED_STATEMENTS):
        return f"<unsupported: {type(stmt).__name__}>"
    return ast.unparse(stmt).splitlines()[0]
