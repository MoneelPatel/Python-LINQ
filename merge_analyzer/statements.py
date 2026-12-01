"""Facts about a single statement: its own parts, and which names it reads/writes.

The CFG (cfg.py) has one node per statement. For a compound statement such
as `if x > 0: ...`, the node stands for just the HEADER (`x > 0`); the
statements in its body get their own nodes. Every analysis therefore needs
to agree on which parts of a statement "belong" to its node. That agreement
lives here, so query_finder.py, cfg.py and dataflow.py all use the same rules:

    own_parts(stmt)        the AST pieces evaluated by the statement's own node
    nested_bodies(stmt)    the statement lists nested inside it (if/for/while/with)
    iter_statements(body)  every statement in a body, recursively, in source order
    names_read(node)       variables a piece of code reads
    names_written(stmt)    variables a statement (re)binds

Function and class bodies are NOT nested bodies: they run later, in their
own scope, so they are analyzed separately (see analyzer.py).
"""

import ast
from typing import Iterator

# Compound statements whose bodies we look inside. Unsupported compound
# statements (try, match, ...) are treated as one opaque node instead.
_LOOPS = (ast.For, ast.While)


def own_parts(stmt: ast.stmt) -> list[ast.AST]:
    """The parts of stmt that its own CFG node evaluates (not its body)."""
    if isinstance(stmt, (ast.If, ast.While)):
        return [stmt.test]
    if isinstance(stmt, ast.For):
        return [stmt.target, stmt.iter]
    if isinstance(stmt, ast.With):
        return list(stmt.items)
    if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
        # Decorators and default values run when `def` runs; the body does not.
        defaults = [d for d in stmt.args.defaults + stmt.args.kw_defaults if d is not None]
        return [*stmt.decorator_list, *defaults]
    if isinstance(stmt, ast.ClassDef):
        return [*stmt.decorator_list, *stmt.bases, *stmt.keywords]
    # Simple statements, and unsupported compound statements as one opaque unit.
    return [stmt]


def nested_bodies(stmt: ast.stmt) -> list[list[ast.stmt]]:
    """The statement lists nested inside stmt that belong to the same scope."""
    if isinstance(stmt, (ast.If, *_LOOPS)):
        return [stmt.body, stmt.orelse]
    if isinstance(stmt, ast.With):
        return [stmt.body]
    return []


def iter_statements(body: list[ast.stmt]) -> Iterator[ast.stmt]:
    """Yield every statement in body, including nested ones, in source order."""
    for stmt in body:
        yield stmt
        for nested in nested_bodies(stmt):
            yield from iter_statements(nested)


def names_read(node: ast.AST) -> set[str]:
    """Variables that node reads, ignoring names bound by its own lambdas/comprehensions."""
    collector = _NameCollector()
    collector.visit(node)
    return collector.loaded


def statement_reads(stmt: ast.stmt) -> set[str]:
    """Variables read by the statement's own node."""
    reads: set[str] = set()
    for part in own_parts(stmt):
        reads |= names_read(part)
    return reads


def names_written(stmt: ast.stmt) -> set[str]:
    """Variables (re)bound by the statement's own node: assignment, for-target, def, import, del..."""
    written: set[str] = set()
    for part in own_parts(stmt):
        collector = _NameCollector()
        collector.visit(part)
        written |= collector.stored
    if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        written.add(stmt.name)
    if isinstance(stmt, (ast.Import, ast.ImportFrom)):
        written |= _imported_names(stmt)
    return written


def _imported_names(stmt: ast.Import | ast.ImportFrom) -> set[str]:
    """Names bound by an import: `import a.b` binds a, `import x as y` binds y."""
    return {alias.asname or alias.name.split(".")[0]
            for alias in stmt.names if alias.name != "*"}


class _NameCollector(ast.NodeVisitor):
    """Collects names read (loaded) and written (stored/deleted) in a piece of code.

    Lambda parameters and comprehension variables are local to the lambda or
    comprehension, so uses of them are not reported as reads of an outer
    variable, and they are never reported as writes.
    """

    def __init__(self) -> None:
        self.loaded: set[str] = set()
        self.stored: set[str] = set()
        self._local_scopes: list[set[str]] = []

    def visit_Name(self, node: ast.Name) -> None:
        if isinstance(node.ctx, ast.Load):
            if not any(node.id in scope for scope in self._local_scopes):
                self.loaded.add(node.id)
        elif not self._local_scopes:
            self.stored.add(node.id)

    def visit_AugAssign(self, node: ast.AugAssign) -> None:
        # `x += 1` reads x as well as writing it.
        if isinstance(node.target, ast.Name):
            self.loaded.add(node.target.id)
        self.generic_visit(node)

    def visit_Lambda(self, node: ast.Lambda) -> None:
        for default in node.args.defaults + node.args.kw_defaults:
            if default is not None:
                self.visit(default)
        self._with_local_names(_lambda_parameters(node), [node.body])

    def visit_ListComp(self, node: ast.ListComp) -> None:
        self._visit_comprehension(node.generators, [node.elt])

    def visit_SetComp(self, node: ast.SetComp) -> None:
        self._visit_comprehension(node.generators, [node.elt])

    def visit_GeneratorExp(self, node: ast.GeneratorExp) -> None:
        self._visit_comprehension(node.generators, [node.elt])

    def visit_DictComp(self, node: ast.DictComp) -> None:
        self._visit_comprehension(node.generators, [node.key, node.value])

    def _visit_comprehension(self, generators: list[ast.comprehension],
                             results: list[ast.expr]) -> None:
        # The first iterable is evaluated outside the comprehension's scope.
        self.visit(generators[0].iter)
        local_names: set[str] = set()
        for generator in generators:
            local_names |= _bound_by_target(generator.target)
        inner_parts: list[ast.AST] = [*results]
        for index, generator in enumerate(generators):
            if index > 0:
                inner_parts.append(generator.iter)
            inner_parts.extend(generator.ifs)
        self._with_local_names(local_names, inner_parts)

    def _with_local_names(self, names: set[str], parts: list[ast.AST]) -> None:
        self._local_scopes.append(names)
        for part in parts:
            self.visit(part)
        self._local_scopes.pop()


def _lambda_parameters(node: ast.Lambda) -> set[str]:
    args = node.args
    params = args.posonlyargs + args.args + args.kwonlyargs
    names = {param.arg for param in params}
    if args.vararg:
        names.add(args.vararg.arg)
    if args.kwarg:
        names.add(args.kwarg.arg)
    return names


def _bound_by_target(target: ast.expr) -> set[str]:
    """Names bound by an assignment-like target such as `x` or `(k, v)`."""
    return {node.id for node in ast.walk(target) if isinstance(node, ast.Name)}
