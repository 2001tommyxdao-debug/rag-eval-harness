# Rolling Activity Reports

A rolling activity report needs three snapshots: period start, period end,
and the as-of date. Comparing only start and end will silently miss
shipments that opened and closed inside the window.

Report parameters cannot be injected into function calls in the FROM clause.
Resolve the parameter into a variable first, then pass the variable.
