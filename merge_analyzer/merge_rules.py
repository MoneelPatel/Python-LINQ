"""The merge rules: small, independent checks that decide if two queries can merge.

Terminology:
    A (the producer)   adults = Query(people).where(lambda p: p.age >= 18).to_list()
    B (the consumer)   names  = Query(adults).where(lambda p: p.name < "M").to_list()
    merged             names  = Query(people).where(lambda p: p.age >= 18)
                                             .where(lambda p: p.name < "M").to_list()

A RULE is a function `(candidate, context) -> (passed, reason)`. The reason
is a plain-English sentence shown in the report whether the rule passes or
fails. A pair is mergeable only if EVERY rule in MERGE_RULES passes.

Rules are conservative: when a rule can't prove something is safe, it fails.
Every rule runs even if an earlier one failed, so the report explains all
the problems at once. That also means each rule must stand on its own and
must not assume another rule passed.

To add a rule: write a function with the signature above and add it to
MERGE_RULES. To remove one: delete its line from MERGE_RULES.

Note on projections (requirement 7): if A contains a select, B's predicate
sees the PROJECTED values. The rewriter therefore always appends B's
where() calls at the very END of A's chain, after any select, never next to
A's earlier where() calls. That placement is always correct, so no rule is
needed for it; see rewriter.build_merged_chain.
"""

import ast
from dataclasses import dataclass
from typing import Callable, Optional

from merge_analyzer.cfg import ControlFlowGraph
from merge_analyzer.dataflow import ReachingDefinitions
from merge_analyzer.mutations import closures_using, describe_element_mutation, describe_mutation
from merge_analyzer.query_finder import QueryInfo
from merge_analyzer.statements import names_written


@dataclass(frozen=True)
class MergeCandidate:
    producer: QueryInfo   # query A, assigned to a variable
    consumer: QueryInfo   # query B, which reads that variable


@dataclass(frozen=True)
class AnalysisContext:
    """Everything known about the body (module or function) containing the pair."""

    body: list[ast.stmt]
    cfg: ControlFlowGraph
    reaching: ReachingDefinitions
    queries: list[QueryInfo]

    def node_id(self, query: QueryInfo) -> int:
        return self.cfg.node_for(query.statement).id

    def statements_between(self, candidate: MergeCandidate) -> list[ast.stmt]:
        """Statements that can run after A and before B, in line order."""
        node_ids = self.cfg.nodes_between(self.node_id(candidate.producer),
                                          self.node_id(candidate.consumer))
        statements = [self.cfg.nodes[n].statement for n in node_ids]
        return sorted((s for s in statements if s is not None), key=lambda s: s.lineno)

    def query_lambdas(self) -> list[ast.Lambda]:
        """Lambdas passed to query operators. They are predicates, not closures to worry about."""
        lambdas: list[ast.Lambda] = []
        for query in self.queries:
            for operator in [*query.operators, *filter(None, [query.terminal])]:
                lambdas.extend(n for n in ast.walk(operator.node) if isinstance(n, ast.Lambda))
        return lambdas


@dataclass(frozen=True)
class RuleResult:
    rule: str       # the rule function's name
    passed: bool
    reason: str


Rule = Callable[[MergeCandidate, AnalysisContext], tuple[bool, str]]


# ---- The rules ----------------------------------------------------------------

def body_is_fully_modelled(candidate: MergeCandidate, context: AnalysisContext) -> tuple[bool, str]:
    """The CFG must model every statement, or the other rules can't be trusted."""
    if not context.cfg.unsupported:
        return True, "every statement in this body is modelled by the control-flow graph"
    lines = ", ".join(str(stmt.lineno) for stmt in context.cfg.unsupported)
    return False, (f"this body contains statements the analysis does not model "
                   f"(try/match/async, line {lines}), so the result can't be trusted")


def consumer_reads_producer_variable(candidate: MergeCandidate, context: AnalysisContext) -> tuple[bool, str]:
    """Rule 1: B must be Query(<A's variable>), nothing more complicated."""
    a, b = candidate.producer, candidate.consumer
    if b.source_name == a.target:
        return True, f"B's source is exactly '{a.target}', the variable A assigns"
    return False, f"B's source is '{ast.unparse(b.source)}', not just '{a.target}'"


def producer_result_can_be_inlined(candidate: MergeCandidate, context: AnalysisContext) -> tuple[bool, str]:
    """A must hand B a plain sequence of items, and merging must not delay A indefinitely."""
    a, b = candidate.producer, candidate.consumer
    if a.terminal is None:
        return True, "A is lazy, so merging does not change when A's operators run"
    if a.terminal_name != "to_list":
        return False, f"A ends in {a.terminal_name}(), not to_list(), so B isn't just filtering A's items"
    if b.terminal is None:
        return False, ("A runs immediately (to_list) but B is lazy; merging would postpone "
                       "A's work to whenever B is eventually used")
    return True, "A builds a list with to_list() and B runs immediately, so B can filter A's items directly"


def consumer_only_filters(candidate: MergeCandidate, context: AnalysisContext) -> tuple[bool, str]:
    """Rule 2: B may only use where(), plus an optional terminal."""
    names = candidate.consumer.operator_names
    others = [name for name in names if name != "where"]
    if others:
        return False, f"B uses {', '.join(others)}, so it does more than filter"
    if not names:
        return False, "B has no where() to fold into A"
    terminal = candidate.consumer.terminal_name
    ending = f", then {terminal}()" if terminal else ""
    return True, f"B only filters ({len(names)} where call(s){ending})"


def only_producer_definition_reaches(candidate: MergeCandidate, context: AnalysisContext) -> tuple[bool, str]:
    """Rule 3: on EVERY path to B, the variable must hold A's result."""
    a, b = candidate.producer, candidate.consumer
    if a.target is None:
        return False, "A is not assigned to a variable"
    producer_def = context.reaching.definition_at(context.node_id(a), a.target)
    reaching = context.reaching.definitions_reaching(context.node_id(b), a.target)
    if reaching == {producer_def}:
        return True, f"on every path to line {b.lineno}, '{a.target}' was last assigned by A (line {a.lineno})"
    others = sorted((d for d in reaching if d != producer_def), key=lambda d: d.lineno)
    details = "; ".join(d.describe() for d in others) or "A's assignment never reaches B"
    return False, f"B can see other values of '{a.target}': {details}"


def intermediate_not_changed_between(candidate: MergeCandidate, context: AnalysisContext) -> tuple[bool, str]:
    """Rule 4: A's result must not be reassigned or mutated before B reads it."""
    a, b = candidate.producer, candidate.consumer
    if a.target is None:
        return False, "A is not assigned to a variable"
    problem = _first_change_between(a.target, candidate, context)
    if problem:
        return False, f"'{a.target}' may change between A and B ({problem})"
    return True, f"'{a.target}' is not reassigned or mutated between line {a.lineno} and line {b.lineno}"


def producer_inputs_unchanged_between(candidate: MergeCandidate, context: AnalysisContext) -> tuple[bool, str]:
    """Rule 5: merging makes A's filters run at B's time, so their inputs must not change in between."""
    a = candidate.producer
    if a.terminal is None:
        return True, "A is lazy, so its operators already run when B runs; merging doesn't change their timing"
    inputs = sorted(a.source_names | a.free_variables)
    for name in inputs:
        problem = _first_change_between(name, candidate, context)
        if problem:
            return False, f"A's input '{name}' may change before B runs ({problem})"
    for stmt in context.statements_between(candidate):
        problem = describe_element_mutation(stmt)
        if problem:
            return False, f"something may change an item A's filters read ({problem})"
    listed = ", ".join(inputs) or "none"
    return True, f"nothing A reads ({listed}) changes between A and B"


MERGE_RULES: list[Rule] = [
    body_is_fully_modelled,
    consumer_reads_producer_variable,
    producer_result_can_be_inlined,
    consumer_only_filters,
    only_producer_definition_reaches,
    intermediate_not_changed_between,
    producer_inputs_unchanged_between,
]


# ---- Running the rules ----------------------------------------------------------

def evaluate_rules(candidate: MergeCandidate, context: AnalysisContext,
                   rules: Optional[list[Rule]] = None) -> list[RuleResult]:
    """Run every rule (MERGE_RULES by default) and collect the results."""
    results = []
    for rule in MERGE_RULES if rules is None else rules:
        passed, reason = rule(candidate, context)
        results.append(RuleResult(rule.__name__, passed, reason))
    return results


def other_uses_of_intermediate(candidate: MergeCandidate, context: AnalysisContext) -> list[int]:
    """Rule 6 (informational): lines other than B that read A's variable.

    The merge is still valid if there are any, but A's assignment must then be
    kept instead of deleted.
    """
    a = candidate.producer
    if a.target is None:
        return []
    producer_def = context.reaching.definition_at(context.node_id(a), a.target)
    consumer_id = context.node_id(candidate.consumer)
    lines = {context.cfg.nodes[n].lineno for n in context.reaching.uses_of(producer_def)
             if n != consumer_id}
    lines |= set(closures_using(context.body, a.target, context.query_lambdas()))
    return sorted(lines)


def _first_change_between(name: str, candidate: MergeCandidate, context: AnalysisContext) -> Optional[str]:
    """Describe the first way `name` might change between A and B, or None if it can't."""
    for stmt in context.statements_between(candidate):
        if name in names_written(stmt):
            return f"line {stmt.lineno} reassigns '{name}'"
        problem = describe_mutation(stmt, name)
        if problem:
            return problem
    closure_lines = closures_using(context.body, name, context.query_lambdas())
    if closure_lines:
        return f"a function or lambda on line {closure_lines[0]} uses '{name}' and could change it when called"
    return None
