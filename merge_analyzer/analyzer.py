"""The orchestrator: run every analysis step on some source code, return reports.

    analyze_source(code)
        1. parse the code with ast.parse
        2. split it into bodies: the module, plus each function (its own scope)
        3. for each body:
             find queries                (query_finder)
             pair each query A that is assigned to a variable with every
             query B whose source mentions that variable
             build the CFG               (cfg)
             compute reaching defs       (dataflow)
             run the rules               (merge_rules)
             build merged code if OK     (rewriter)
        4. return one MergeReport per pair, ready for reporter.py to format

This module decides nothing on its own and prints nothing. It only wires
the other modules together.
"""

import ast
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from merge_analyzer.cfg import build_cfg
from merge_analyzer.dataflow import compute_reaching_definitions
from merge_analyzer.merge_rules import (
    AnalysisContext,
    MergeCandidate,
    RuleResult,
    evaluate_rules,
    other_uses_of_intermediate,
)
from merge_analyzer.query_finder import QueryInfo, find_queries
from merge_analyzer.rewriter import RewriteResult, rewrite

MODULE_SCOPE = "<module>"


@dataclass(frozen=True)
class MergeReport:
    scope: str                          # "<module>" or the function's name
    candidate: MergeCandidate
    results: list[RuleResult]
    other_uses: list[int]               # lines (besides B) that read A's variable
    rewrite: Optional[RewriteResult]    # only for mergeable pairs

    @property
    def mergeable(self) -> bool:
        return all(result.passed for result in self.results)


def analyze_file(path: str | Path) -> list[MergeReport]:
    return analyze_source(Path(path).read_text())


def analyze_source(source: str) -> list[MergeReport]:
    """Find every candidate pair in source and decide whether each can be merged."""
    tree = ast.parse(source)
    reports: list[MergeReport] = []
    for scope_name, body in _scopes(tree):
        reports.extend(_analyze_body(scope_name, body, source))
    return sorted(reports, key=lambda r: (r.candidate.consumer.lineno, r.candidate.producer.lineno))


def candidate_pairs(queries: list[QueryInfo]) -> list[MergeCandidate]:
    """Every (A, B) where A is assigned to a variable and B's source reads it."""
    return [MergeCandidate(a, b) for a in queries if a.target is not None
            for b in queries if b is not a and a.target in b.source_names]


def _scopes(tree: ast.Module) -> list[tuple[str, list[ast.stmt]]]:
    """The module body, then every function body (each is analyzed separately)."""
    scopes = [(MODULE_SCOPE, tree.body)]
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            scopes.append((node.name, node.body))
    return scopes


def _analyze_body(scope_name: str, body: list[ast.stmt], source: str) -> list[MergeReport]:
    queries = find_queries(body)
    candidates = candidate_pairs(queries)
    if not candidates:
        return []   # skip building a CFG for bodies with nothing to merge
    cfg = build_cfg(body)
    context = AnalysisContext(body, cfg, compute_reaching_definitions(cfg), queries)
    return [_report_for(scope_name, candidate, context, source) for candidate in candidates]


def _report_for(scope_name: str, candidate: MergeCandidate, context: AnalysisContext,
                source: str) -> MergeReport:
    results = evaluate_rules(candidate, context)
    other_uses = other_uses_of_intermediate(candidate, context)
    merged = None
    if all(result.passed for result in results):
        merged = rewrite(source, candidate, remove_producer=not other_uses)
    return MergeReport(scope_name, candidate, results, other_uses, merged)
