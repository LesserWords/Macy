## MODIFIED Requirements

### Requirement: Data invariants and uniqueness constraints
The schema SHALL enforce single active run per campaign (`runs_one_active`) and source domain uniqueness per workspace, and per pack for shared sources (partial unique indexes).

#### Scenario: Second active run is rejected
- **WHEN** a second run with status `queued` or `running` is inserted for the same campaign
- **THEN** PostgreSQL rejects the insertion with a unique constraint violation
- **Tests:** `tests/test_schema_constraints.py::test_runs_one_active_constraint`
