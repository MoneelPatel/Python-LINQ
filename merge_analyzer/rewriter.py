"""Produce the merged source code for a mergeable pair of queries.

Given
    adults = Query(people).where(is_adult).to_list()        # A
    names  = Query(adults).where(starts_with_a).to_list()   # B
the merged query is A's chain WITHOUT its terminal, then B's where() calls,
then B's terminal:
    names  = Query(people).where(is_adult).where(starts_with_a).to_list()

B's filters always go at the very END of A's chain. If A contains a
select(), B's predicate was written for the selected values, so it must run
after the select, not next to A's earlier where() calls.

If nothing else uses A's variable, A's assignment is removed.

The rewrite works on a fresh parse of the source so the analyzer's own AST
is never modified. Output is generated with ast.unparse, which drops
comments and original formatting; that is a known limitation.
"""

import ast
import copy
from dataclasses import dataclass

from merge_analyzer.merge_rules import MergeCandidate
from merge_analyzer.query_finder import QueryInfo


@dataclass(frozen=True)
class RewriteResult:
    before: str             # A and B as originally written
    after: str              # the merged statement (plus A, if it had to be kept)
    merged_query: str       # just the merged query expression
    new_source: str         # the whole file, rewritten
    producer_removed: bool


def rewrite(source: str, candidate: MergeCandidate, remove_producer: bool) -> RewriteResult:
    """Merge candidate.consumer into candidate.producer in source."""
    a, b = candidate.producer, candidate.consumer
    merged = build_merged_chain(a, b)
    tree = ast.parse(source)
    new_b_statement = _replace_in_tree(tree, b, merged, remove_producer, a)
    after_parts = [] if remove_producer else [_display(a.statement, a.node)]
    after_parts.append(_display(new_b_statement, merged))
    return RewriteResult(
        before=_display(a.statement, a.node) + "\n" + _display(b.statement, b.node),
        after="\n".join(after_parts),
        merged_query=ast.unparse(merged),
        new_source=ast.unparse(tree),
        producer_removed=remove_producer,
    )


def build_merged_chain(producer: QueryInfo, consumer: QueryInfo) -> ast.Call:
    """A's chain (minus its terminal) + B's where() calls + B's terminal."""
    if producer.terminal is not None:
        chain = producer.terminal.node.func.value  # type: ignore[attr-defined]
    else:
        chain = producer.node
    merged: ast.expr = copy.deepcopy(chain)
    for operator in [*consumer.operators, *filter(None, [consumer.terminal])]:
        merged = ast.Call(
            func=ast.Attribute(value=merged, attr=operator.name, ctx=ast.Load()),
            args=copy.deepcopy(operator.node.args),
            keywords=copy.deepcopy(operator.node.keywords),
        )
    return ast.fix_missing_locations(merged)  # type: ignore[return-value]


def _replace_in_tree(tree: ast.Module, consumer: QueryInfo, merged: ast.Call,
                     remove_producer: bool, producer: QueryInfo) -> ast.stmt:
    """Swap B's chain for the merged one (and drop A if asked). Returns B's new statement."""
    replacer = _Replacer(old_chain=consumer.node, new_chain=merged,
                         removed_statement=producer.statement if remove_producer else None)
    replacer.visit(tree)
    _fill_empty_bodies(tree)
    ast.fix_missing_locations(tree)
    assert replacer.new_statement is not None, "consumer statement not found in source"
    return replacer.new_statement


class _Replacer(ast.NodeTransformer):
    """Finds nodes in the fresh tree by their position in the source."""

    def __init__(self, old_chain: ast.Call, new_chain: ast.Call, removed_statement: ast.stmt | None):
        self.old_chain_position = _position(old_chain)
        self.new_chain = new_chain
        self.removed_position = _position(removed_statement) if removed_statement else None
        self.new_statement: ast.stmt | None = None
        self._current_statement: ast.stmt | None = None

    def visit(self, node: ast.AST) -> ast.AST | None:
        if isinstance(node, ast.stmt):
            if _position(node) == self.removed_position:
                return None   # returning None deletes a statement from its list
            outer, self._current_statement = self._current_statement, node
            result = super().visit(node)
            self._current_statement = outer
            return result
        if isinstance(node, ast.Call) and _position(node) == self.old_chain_position:
            self.new_statement = self._current_statement
            return copy.deepcopy(self.new_chain)
        return super().visit(node)


def _position(node: ast.AST) -> tuple[int, int, int | None, int | None]:
    return (node.lineno, node.col_offset, node.end_lineno, node.end_col_offset)  # type: ignore[attr-defined]


def _fill_empty_bodies(tree: ast.AST) -> None:
    """Removing A could leave e.g. `with f:` with no body, which is invalid Python."""
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if isinstance(body, list) and not body:
            node.body = [ast.Pass()]  # type: ignore[attr-defined]


def _display(statement: ast.stmt, chain: ast.Call) -> str:
    """The statement as text, or just the query if the statement is a whole if/for/while block."""
    if isinstance(statement, (ast.If, ast.For, ast.While, ast.With)):
        return ast.unparse(chain)
    return ast.unparse(statement)
