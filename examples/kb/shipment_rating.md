# Shipment Rating

Northwind rates a shipment by summing rate deltas across the billing period.

Use SUM over the rate transaction deltas. Reading the latest row instead
gives you the current rate, not the change over the period. This is the
single most common rating bug.

Rate profiles are tenant-specific. The route profile id differs per customer
and must be fetched live from the customer's database. It is never stored in
this knowledge base.
