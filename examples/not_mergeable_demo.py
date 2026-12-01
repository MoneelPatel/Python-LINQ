"""Query pairs the analyzer must REFUSE to merge, roughly one per rule.

    python -m merge_analyzer examples/not_mergeable_demo.py

Each section reuses the same shape, A then B, and breaks exactly one rule.
"""

import random

from pylinq import Query

numbers = list(range(20))
flag = random.random() > 0.5

# B does more than filter (consumer_only_filters)
evens = Query(numbers).where(lambda n: n % 2 == 0).to_list()
doubled = Query(evens).select(lambda n: n * 2).to_list()

# The intermediate is reassigned on one branch (only_producer_definition_reaches)
odds = Query(numbers).where(lambda n: n % 2 == 1).to_list()
if flag:
    odds = []
big_odds = Query(odds).where(lambda n: n > 10).to_list()

# The intermediate is mutated in between (intermediate_not_changed_between)
small = Query(numbers).where(lambda n: n < 5).to_list()
small.append(100)
small_but_big = Query(small).where(lambda n: n > 50).to_list()

# A free variable used by A's filter changes in between (producer_inputs_unchanged_between)
limit = 10
under_limit = Query(numbers).where(lambda n: n < limit).to_list()
limit = 3
under_limit_evens = Query(under_limit).where(lambda n: n % 2 == 0).to_list()

# A's source is mutated in between (producer_inputs_unchanged_between)
threes = Query(numbers).where(lambda n: n % 3 == 0).to_list()
numbers.append(99)
big_threes = Query(threes).where(lambda n: n > 9).to_list()

# A produces a set, not a list (producer_result_can_be_inlined)
unique = Query(numbers).where(lambda n: n > 15).to_set()
unique_odd = Query(unique).where(lambda n: n % 2 == 1).to_list()

# B's source is an expression, not just the variable (consumer_reads_producer_variable)
low = Query(numbers).where(lambda n: n < 3).to_list()
low_and_more = Query(low + [50]).where(lambda n: n > 1).to_list()

# The intermediate is only defined inside a loop (only_producer_definition_reaches)
for attempt in range(3):
    picked = Query(numbers).where(lambda n: n > attempt).to_list()
picked_even = Query(picked).where(lambda n: n % 2 == 0).to_list()
