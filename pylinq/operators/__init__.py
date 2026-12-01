"""The operator functions behind every Query method, grouped by category.

Each module holds small standalone functions. Non-terminal operators are
generators that take an iterable and yield results lazily; terminal operators
consume the iterable and return a value. `pylinq/query.py` calls these
functions; it contains no query logic of its own.

    filtering.py     where, select, select_many
    ordering.py      sort_by_keys (used by order_by / then_by)
    partitioning.py  take, skip, take_while, skip_while
    set_ops.py       distinct, union, intersect, except_
    grouping.py      group_by, join
    terminal.py      to_list, first, count, sum, ... (everything that returns a value)
"""
