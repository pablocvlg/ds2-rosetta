"""The agent's tools (docs/PLAN.md section 10).

Every tool takes a Library and returns
{"tool", "status", "facts", "sources", "labels"}. Code computes every number in
the facts. Nothing depends on the mock's field names: each field is found by its
role, from the registry's roles first and the profiler and field names second.
"""
