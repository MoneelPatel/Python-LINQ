"""Reaching definitions and def-use information over a CFG.

A DEFINITION is a CFG node that (re)binds a variable, such as `x = ...`,
`for x in ...` or `def x(): ...`. A definition of x REACHES a node if there
is a path from the definition to that node along which x is not
redefined. The merge rules use this to ask, for example: "when query B
reads `adults`, which assignment(s) of `adults` could it be seeing?"

The ENTRY node defines every variable with a special "entry" definition,
meaning "whatever value the variable had before this body started" (a
parameter, a global, a builtin, or nothing at all). If an entry definition
reaches a use, there is a path on which the body itself never assigned the
variable, e.g. a loop that ran zero times.

Algorithm: the standard iterative one. For every node n:

    IN[n]  = union of OUT[p] for every predecessor p
    OUT[n] = definitions made at n  +  (IN[n] minus earlier definitions of
             the variables n redefines)

Repeat over all nodes until nothing changes. A worklist would be faster;
looping until stable is easier to read and plenty fast for one function.
"""

from dataclasses import dataclass

from merge_analyzer.cfg import ControlFlowGraph
from merge_analyzer.statements import names_written, statement_reads


@dataclass(frozen=True)
class Definition:
    variable: str
    node_id: int
    lineno: int
    from_entry: bool = False   # True for the pseudo-definition at ENTRY

    def describe(self) -> str:
        if self.from_entry:
            return f"'{self.variable}' as it was before this code (never assigned here)"
        return f"'{self.variable}' assigned on line {self.lineno}"


@dataclass
class ReachingDefinitions:
    cfg: ControlFlowGraph
    defs_at: dict[int, frozenset[str]]          # variables each node writes
    uses_at: dict[int, frozenset[str]]          # variables each node reads
    reach_in: dict[int, frozenset[Definition]]  # definitions reaching the START of each node

    def definitions_reaching(self, node_id: int, variable: str) -> set[Definition]:
        """Definitions of variable that can be the current one when node_id runs."""
        return {d for d in self.reach_in[node_id] if d.variable == variable}

    def definition_at(self, node_id: int, variable: str) -> Definition:
        """The definition of variable made by node_id itself."""
        node = self.cfg.nodes[node_id]
        if variable not in self.defs_at[node_id]:
            raise KeyError(f"line {node.lineno} does not assign '{variable}'")
        return Definition(variable, node_id, node.lineno)

    def uses_of(self, definition: Definition) -> list[int]:
        """Nodes that read definition.variable while this definition is the current one."""
        return sorted(node_id for node_id, used in self.uses_at.items()
                      if definition.variable in used and definition in self.reach_in[node_id])


def compute_reaching_definitions(cfg: ControlFlowGraph) -> ReachingDefinitions:
    """Run reaching-definitions analysis over cfg."""
    defs_at, uses_at = _defs_and_uses(cfg)
    generated = _generated_definitions(cfg, defs_at, uses_at)
    reach_in: dict[int, frozenset[Definition]] = {n: frozenset() for n in cfg.nodes}
    reach_out: dict[int, frozenset[Definition]] = {n: frozenset() for n in cfg.nodes}
    changed = True
    while changed:
        changed = False
        for node_id, node in cfg.nodes.items():
            new_in = frozenset().union(*(reach_out[p] for p in node.predecessors))
            survivors = {d for d in new_in if d.variable not in defs_at[node_id]}
            new_out = frozenset(generated[node_id] | survivors)
            if new_in != reach_in[node_id] or new_out != reach_out[node_id]:
                reach_in[node_id], reach_out[node_id] = new_in, new_out
                changed = True
    return ReachingDefinitions(cfg, defs_at, uses_at, reach_in)


def _defs_and_uses(cfg: ControlFlowGraph) -> tuple[dict[int, frozenset[str]], dict[int, frozenset[str]]]:
    defs_at: dict[int, frozenset[str]] = {}
    uses_at: dict[int, frozenset[str]] = {}
    for node_id, node in cfg.nodes.items():
        if node.statement is None:
            defs_at[node_id], uses_at[node_id] = frozenset(), frozenset()
        else:
            defs_at[node_id] = frozenset(names_written(node.statement))
            uses_at[node_id] = frozenset(statement_reads(node.statement))
    return defs_at, uses_at


def _generated_definitions(cfg: ControlFlowGraph, defs_at: dict[int, frozenset[str]],
                           uses_at: dict[int, frozenset[str]]) -> dict[int, set[Definition]]:
    """The definitions each node creates; ENTRY creates one 'entry' definition per variable."""
    generated = {node_id: {Definition(v, node_id, cfg.nodes[node_id].lineno) for v in names}
                 for node_id, names in defs_at.items()}
    every_variable = set().union(*defs_at.values(), *uses_at.values())
    generated[cfg.entry_id] = {Definition(v, cfg.entry_id, 0, from_entry=True)
                               for v in every_variable}
    return generated
