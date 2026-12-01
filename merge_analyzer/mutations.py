"""Can a statement change the object a variable refers to?

The merge rules need to know whether anything between query A and query B
might change A's result, A's source, or values A's filters read. Rebinding
a name (`x = ...`) is found with statements.names_written. This module finds
the other ways an object can change without its name being rebound:

    xs.append(4)          calling a method that is not known to be read-only
    xs[0] = 4, xs.n = 1   assigning into the object
    helper(xs)            passing it to a function we can't see into
    ys = xs               creating an alias, which could be mutated later
    def f(): xs.clear()   a nested function or lambda that uses it

Every check is deliberately over-cautious: when unsure, we report a change.
The allow-lists below are the only places that say "this is safe"; extend
them if the analysis is too strict for your code.

Known gap (documented in the README): we do not track aliases of ELEMENTS.
`for p in people: p.age = 1` is caught (it assigns into an attribute), but
`for p in people: birthday(p)` is not, because birthday might mutate p.
"""

import ast
from typing import Iterable, Optional

from merge_analyzer.statements import own_parts

# Methods that never modify the object they are called on.
SAFE_METHODS = frozenset({"copy", "count", "index", "get", "keys", "values", "items"})

# Functions that never modify their arguments.
SAFE_FUNCTIONS = frozenset({
    "len", "print", "repr", "str", "bool", "id", "type", "isinstance",
    "list", "tuple", "set", "frozenset", "dict", "sorted", "reversed",
    "sum", "min", "max", "any", "all", "enumerate", "zip", "iter",
    "Query",
})


def describe_mutation(stmt: ast.stmt, name: str) -> Optional[str]:
    """A reason if stmt might change the object `name` refers to, else None."""
    for part in own_parts(stmt):
        for node in ast.walk(part):
            reason = (_mutating_method_call(node, name)
                      or _assignment_into(node, name)
                      or _passed_to_unknown_function(node, name)
                      or _alias_created(node, name))
            if reason:
                return f"line {node.lineno}: {reason}"
    return None


def describe_element_mutation(stmt: ast.stmt) -> Optional[str]:
    """A reason if stmt assigns into ANY attribute or item (e.g. `p.age = 3`).

    We can't tell which objects such an assignment touches, so it might be
    changing an element that a filter reads.
    """
    for part in own_parts(stmt):
        for node in ast.walk(part):
            if isinstance(node, (ast.Attribute, ast.Subscript)) and \
                    isinstance(node.ctx, (ast.Store, ast.Del)):
                return f"line {node.lineno}: assigns into {ast.unparse(node)}"
    return None


def closures_using(body: list[ast.stmt], name: str, ignored: Iterable[ast.AST] = ()) -> list[int]:
    """Lines of nested functions, classes and lambdas in body that mention `name`.

    Such code can run at any time it is called, so it may change `name`
    behind our back. `ignored` lists lambdas known to be harmless
    (e.g. the predicates passed to query operators).
    """
    ignored_ids = {id(node) for node in ignored}
    lines: set[int] = set()
    for stmt in body:
        for node in ast.walk(stmt):
            is_closure = isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef,
                                           ast.ClassDef, ast.Lambda))
            if is_closure and id(node) not in ignored_ids and _mentions(node, name):
                lines.add(node.lineno)
    return sorted(lines)


def _mutating_method_call(node: ast.AST, name: str) -> Optional[str]:
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
            and _is_name(node.func.value, name) and node.func.attr not in SAFE_METHODS:
        return f"calls {name}.{node.func.attr}(...), which may modify it"
    return None


def _assignment_into(node: ast.AST, name: str) -> Optional[str]:
    if isinstance(node, (ast.Attribute, ast.Subscript)) \
            and isinstance(node.ctx, (ast.Store, ast.Del)) and _root_name(node) == name:
        return f"assigns into {ast.unparse(node)}"
    return None


def _passed_to_unknown_function(node: ast.AST, name: str) -> Optional[str]:
    if not isinstance(node, ast.Call):
        return None
    if isinstance(node.func, ast.Name) and node.func.id in SAFE_FUNCTIONS:
        return None
    arguments = [*node.args, *(keyword.value for keyword in node.keywords)]
    for argument in arguments:
        if _is_name(argument, name) or \
                (isinstance(argument, ast.Starred) and _is_name(argument.value, name)):
            return f"passes {name} to {ast.unparse(node.func)}(...), which might modify it"
    return None


def _alias_created(node: ast.AST, name: str) -> Optional[str]:
    """`other = name` or `other = [name, ...]`: changes through `other` would be invisible."""
    if isinstance(node, (ast.Assign, ast.AnnAssign, ast.NamedExpr)) and node.value is not None:
        value = node.value
        if _is_name(value, name):
            return f"creates another name for {name}"
        if isinstance(value, (ast.List, ast.Tuple, ast.Set)) and \
                any(_is_name(element, name) for element in value.elts):
            return f"stores {name} inside a new container"
    return None


def _root_name(node: ast.expr) -> Optional[str]:
    """'xs' for xs[0].attr[1]: follow .value until we reach a plain name."""
    while isinstance(node, (ast.Attribute, ast.Subscript)):
        node = node.value
    return node.id if isinstance(node, ast.Name) else None


def _is_name(node: Optional[ast.AST], name: str) -> bool:
    return isinstance(node, ast.Name) and node.id == name


def _mentions(node: ast.AST, name: str) -> bool:
    return any(_is_name(child, name) for child in ast.walk(node))
