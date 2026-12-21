<!-- Copy to .github/pull_request_template.md in M0-01 -->
## <PR id> — <title>

**Plan:** docs/plans/M?.md#<pr-id> · **Feature(s):** F?? · **ADR(s):** ??? · **OpenSpec change:** `<change-id>`

### What / why
<!-- 2–4 lines -->

### Threat model / abuse cases
<!-- Required when the PR touches auth, invites, tokens, OAuth, sessions, roles, or capabilities (ADR-043, H2-06).
     Otherwise write "N/A: no trust boundary changed." Keep wording at summary level (SECURITY.md). -->
- **Trust boundary and assets:** …
- **Abuse cases (each one has a test):** <actor> tries <action> → denied — test: `tests/…::test_…`
- [ ] `/security-review` ran on this branch; findings fixed or listed here

### Steps (from plan) — tick with evidence
- [ ] Step 1 → verify: <command or observation> — result: …
- [ ] Step 2 → verify: …

### Universal checks (all required)
- [ ] OpenSpec change proposed; scenarios ↔ tests listed in `tasks.md`; `openspec validate` green
- [ ] Tests written first: a `test(red):` commit precedes the green commit and its new tests fail (CI `red-evidence`, ADR-043)
- [ ] `scripts/check.sh` green locally (lint, types, complexity, dead code, duplication, boundaries, tenant scoping, squawk, translations)
- [ ] diff coverage 100 % on `engine/` + `plugins/`; branch coverage ≥ 90 %
- [ ] Offline E2E green; user-facing change adds/updates its journey step
- [ ] Regression evals green (only if `prompts/` or `packs/` changed)
- [ ] Migration reviewed: `db/schema.sql` diff makes sense; squawk clean (only if `db/` changed)
- [ ] No secrets in diff; no vendor names/keys in env or Compose files
- [ ] UI strings translated in pt-BR and en-US (only if UI changed)
- [ ] Docs updated: feature status, ADR if a decision changed, runbook if ops changed
- [ ] PR ≤ ~400 changed lines excluding tests/fixtures (else split)
- [ ] Issue named with `Closes #n` or `Part of #n`; a merge into `dev` does not close it, so the merger closes it by hand ([runbook §6.1](../docs/guides/milestone-delivery-runbook.md#61-orchestrator-review-and-merge))

### Code review
- [ ] (agent-authored PRs) `macy-code-reviewer` ran on this branch, or its invariant list was applied by hand; every `block`/`high` finding fixed or answered here
<!-- Paste its verdict and findings. -->

### Evidence
<!-- red test output, screenshots, eval results, cost of eval run -->
