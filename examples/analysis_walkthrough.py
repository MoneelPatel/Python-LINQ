"""Step through the analysis pipeline by hand, printing each intermediate result.

    python examples/analysis_walkthrough.py

Edit CODE below and rerun to see how each stage reacts. For example, delete
the `if flag:` block and the pair becomes mergeable.
"""

import ast

from merge_analyzer.analyzer import analyze_source
from merge_analyzer.cfg import build_cfg
from merge_analyzer.dataflow import compute_reaching_definitions
from merge_analyzer.query_finder import find_queries
from merge_analyzer.reporter import format_text

CODE = """\
adults = Query(people).where(lambda p: p.age > 18).to_list()
if flag:
    adults = []
names = Query(adults).where(lambda p: p.name.startswith(letter)).to_list()
"""


def heading(title: str) -> None:
    print(f"\n=== {title} ===")


def main() -> None:
    print(CODE)
    body = ast.parse(CODE).body

    heading("Step 1: query_finder -> QueryInfo")
    queries = find_queries(body)
    for q in queries:
        print(f"line {q.lineno}: target={q.target!r} source={q.source_name!r} "
              f"operators={q.operator_names} terminal={q.terminal_name!r} "
              f"free_variables={sorted(q.free_variables)}")

    heading("Step 2: cfg -> control-flow graph (one node per statement)")
    cfg = build_cfg(body)
    print(cfg.describe())

    heading("Step 3: dataflow -> which assignments of 'adults' reach the second query?")
    reaching = compute_reaching_definitions(cfg)
    consumer_node = cfg.node_for(queries[-1].statement).id
    for definition in sorted(reaching.definitions_reaching(consumer_node, "adults"),
                             key=lambda d: d.lineno):
        print("  ", definition.describe())

    heading("Step 4: merge_rules + reporter -> final report")
    print(format_text(analyze_source(CODE), "<CODE>"))


if __name__ == "__main__":
    main()
