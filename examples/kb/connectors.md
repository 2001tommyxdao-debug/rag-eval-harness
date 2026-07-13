# Connectors

Northwind supports connectors for chat, email, and document stores.

A connector sync failure is almost always one of three things: an expired
OAuth token, a permissions scope that was narrowed on the customer side, or
a rate limit on the upstream API. Check the token first.

Field aliases are per-database and tenant-specific. They must be looked up
live and are never recalled from memory.
