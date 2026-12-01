"""merge_analyzer: static analysis that finds pylinq queries that can be merged.

Pipeline (each step is its own module):

    source text --ast.parse--> AST
    AST          --query_finder--> QueryInfo objects
    each body    --cfg--> ControlFlowGraph
    CFG          --dataflow--> reaching definitions
    QueryInfo + CFG + dataflow --merge_rules--> pass/fail per rule
    mergeable pairs --rewriter--> merged source
    everything   --reporter--> text / JSON

Supporting modules:
    statements.py  which names a single statement reads and writes
    mutations.py   whether a statement might change a variable's object
    analyzer.py    runs the steps above in order (the only module that knows them all)
    cli.py         command-line entry point: python -m merge_analyzer file.py
"""
