# Deliver a Milestone with Parallel Agent Sessions

Use this runbook when one orchestrator session delivers a milestone through one implementing session per issue. It turns the lessons of the M18-06 run into fixed steps and checklists.

> **Reference:** [AGENTS.md §3 Test-first workflow](../../AGENTS.md) · [macy-code-reviewer](../../.claude/agents/macy-code-reviewer.md) · [PR template](../../.github/pull_request_template.md) · [Plans](../plans/README.md) · [Developer Guide](developer-guide.md)

---

## Quick Summary

- **Plan before code:** Map every scope bullet of every issue to one slice task and one test before the first session starts.
- **Gate before PR:** The implementing session runs the full slice checklist and `macy-code-reviewer` before it opens the PR. The orchestrator re-reviews the exact head.
- **Serialize hotspots:** Parallel slices that touch the same counters or files merge one at a time, and the next slice rebases first.
- **Close with a sweep:** One close-out PR ticks `tasks.md`, fixes cross-slice docs, and links every follow-up issue.

---

## 1. How It Works

The orchestrator plans, routes, starts sessions, reviews and merges. Each implementing session owns one issue, one worktree and one branch.

```mermaid
flowchart TD
    A["Phase 0: Environment check"] --> B["Phase 1: Scope and hotspot plan"]
    B --> C["Phase 2: Start one session per ready issue"]
    C --> D["Session: red, green, slice checklist, pre-PR review"]
    D --> E["Session: open PR with checklist and verdict"]
    E --> F{"Orchestrator review on exact head: ready and all required checks green?"}
    F -- "No" --> D
    F -- "Yes" --> G["Merge with --match-head-commit"]
    G --> H["Tell other open sessions: rebase on origin/dev"]
    H --> I{"All issues merged?"}
    I -- "No" --> C
    I -- "Yes" --> J["Phase 3: Close-out PR and report"]
```

---

## 2. Phase 0: Check the Environment

1. Cut the orchestrator worktree from `origin/dev`, not `main`.
2. Confirm `.agents/project.yaml` exists in the worktree and sets `egress: open`.
3. Run `agent-route doctor` with `PYTHONUTF8=1` set (a Windows console cannot print `→` otherwise).
4. Confirm the doctor prints a `DELEGATE:` line before you plan any `agy` work.
5. Confirm local `dev` equals `origin/dev`.
6. Confirm `dev` CI is green. If a test is flaky, file it and name it in every brief.

---

## 3. Phase 1: Plan Scope and Hotspots

### 3.1 Scope map (blocks unowned work)

1. List every scope bullet of every issue in the milestone.
2. Map each bullet to one slice task in `tasks.md` and to one named test.
3. Map every `#### Scenario` in the change's spec deltas to one slice.
4. File an issue now for any bullet or scenario that no slice owns.
5. Decide `Closes #n` or `Part of #n` per PR. Use `Closes` only on the PR that completes all scope of the issue.

`agy` may run this survey read-only. Check every file and line it cites before you use it.

### 3.2 Hotspot plan (blocks merge conflicts)

List the shared items that more than one slice changes. Give each a single owner or a merge order.

| Hotspot | Rule |
|---------|------|
| Counters in tests (for example the MCP tool count in `tests/test_mcp_editorial_gate2.py`) | The slice that merges second rebases and bumps the count. Name the expected final value in each brief. |
| Migration numbers (`db/migrations/<date><nnnnnn>_*.sql`) | Reserve one number per slice in the plan. |
| Acceptance-criteria IDs in `docs/features/F*.md` | Reserve one AC ID per slice in the plan. |
| `ACTION_ROLES`, edit paths in `engine/services.py`, placement and capability lists in tests | Merge one slice at a time. The next slice rebases on `origin/dev` before its review. |
| `tasks.md` checkboxes | Each scenario has a `- **Slice:** S<n>` line. A slice ticks its own box; the close-out PR ticks the rest (see 6.3). |

### 3.3 Waves

1. Start an issue only when every item in its **Needs** line is merged into `dev`.
2. Run slices in parallel only when the hotspot plan says their shared items are safe.
3. Prefer two small PRs over one PR above ~400 non-test lines.

---

## 4. Phase 2: Start Sessions

1. Start sessions from a turn that the user typed. A turn that a background event started can only propose session cards.
2. Put `git fetch && git switch -C <branch> origin/dev` as step 1 of every brief. A proposal card does not keep `source_branch`.
3. Fill every placeholder of the brief template in section 7.
4. Give each session its `agy` survey file and the hotspot rules that apply to it.

---

## 5. Slice Checklist (Implementing Session, Before the PR)

Run every item. Paste the checklist with results into the PR body.

| # | Check | What went wrong in M18-06 |
|---|-------|---------------------------|
| 1 | The `test(red): … (#n)` commit comes first. Stubs return wrong-but-valid values; they never always raise. | Red commits in #202, #203 and #204 used raising stubs; the reviewer rejected them (invariant 11). |
| 2 | Python, web and e2e tests for the slice are all in the red commit. | Web and e2e tests arrived only in green commits. |
| 3 | DB tests run locally against a `*_test` database only. Prefer a throwaway stack (`docker compose -p <name>`) over the shared dev stack. Run `scripts/red_evidence.py` with `TEST_DATABASE_URL` set: without it, DB tests fail on the conftest guard, which counts as red evidence. After a red e2e run or a web change, rebuild the web bundle (`npm --prefix web run build`): `check.sh` stops on an old build (#335). The full run copies the test DB for each worker. A single-process run leaves e2e rows in it, so recreate it after one (#225). | A wrong column name reached CI because no DB test ran locally. A red check without a DB passed on the wrong failure. A stale red build failed a green e2e test, and leftover global sources failed a DB test (#226). |
| 4 | `diff-cover --fail-under=100` passes locally. Every new branch has a test, including deny cases (viewer, other workspace, not found, old revision). | Coverage gaps failed CI after the push. |
| 5 | Test fixtures patch the narrowest seam (for example `safe_http.resolve_and_validate_host`), never a global such as `socket.getaddrinfo`. | A global DNS patch broke every DB connection in one test module. |
| 6 | Add `- **Slice:** S<n>` and `- **Tests:**` lines to this slice's own scenarios, tick the slice box, and run `uv run python scripts/check_traceability.py`. The check skips scenarios of unticked slices and names the slice of each failure. Name a web test as `web/src/<file>.test.tsx::<test title>` (#353). A `Slice:` line that names no slice of `tasks.md` fails. | Ticking one box made the check demand tests of unbuilt slices. |
| 7 | User-facing slices add one e2e journey step with an axe check, and restore any shared state they change. | Reviews asked for missing journey steps. |
| 8 | Disabled controls show their reason as visible text linked with `aria-describedby`. Errors inside a modal show inside the modal. | Reasons hidden in `title`; errors hidden behind the modal backdrop. |
| 9 | New strings exist in `pt-BR` and `en-US`, with `_one`/`_other` keys for counts. | Missing plural keys. |
| 10 | Docs change with the behaviour: user guide, `F*` acceptance criteria, ADRs, `DATA-MODEL.md`, `runbook.md`, spec deltas. | Reviews found stale guides and spec drift. |
| 11 | New roles, routes, tables, MCP tools or outbound URLs: fill **Threat model / abuse cases** and run `/security-review`. | A missing threat model; an SSRF rebinding gap found in review. |
| 12 | Rebase on `origin/dev`, then re-run checks 3 to 6 just before you push. | Several PRs went stale or conflicting after another slice merged. |
| 13 | Run `macy-code-reviewer` on the head and fix every `block` and `high` finding. Paste the verdict under **Code review**. | The review ran only after the PR, so each finding cost a full round. |
| 14 | Report the PR URL, exact head SHA, checklist results and `agy` call count. | Reports varied and missed items. |
| 15 | A `MODIFIED` requirement header must exist in `openspec/specs/<capability>/spec.md`; `check_traceability.py` fails otherwise (#242). Keep each requirement text under 500 characters. | `openspec archive` refused the change at close-out (#218). |

---

## 6. Phase 3: Review, Merge and Close Out

### 6.1 Orchestrator review and merge

1. Fetch the head into a named ref: `git fetch origin +pull/<n>/head:refs/remotes/pr/<n>`. Do not read `FETCH_HEAD`; parallel reviewers overwrite it.
2. Run `macy-code-reviewer` on the exact head SHA.
3. Send all findings to the session in one message. Name the expected final value of any hotspot.
4. Merge only when the verdict is `ready for owner merge` and all required checks are green on the same SHA.
5. The owner merges (see [runbook.md](../runbook.md)). The orchestrator merges only under the owner's standing approval for the run, with `gh pr merge <n> --merge --admin --match-head-commit <sha>`.
6. File one follow-up issue for every open `medium` finding before you close the issue.
7. After the merge, run `uv run python scripts/close_merged_issues.py <pr>`. It closes each `Closes #n` issue (#245).

   GitHub closes these only on a merge into `main`. Close by hand any issue that the body names another way.
8. Remove the worktree, delete the branch and archive the session.
9. Tell every other open session that `dev` moved and which hotspots changed.

### 6.2 Verification and Troubleshooting: CI failures

| Symptom | Action |
|---------|--------|
| Fails before repo code runs (registry auth, rate limit) | Re-run once. If it fails again, file a CI issue. |
| Fails only in a known flaky test | Re-run once. Link the flaky-test issue in the PR. File an issue for a new one; there is no other flake ledger. |
| The local gate failed only in named tests | Fix the cause, then use the short way back below. |
| `stack-smoke` fails with "address already in use" on a host port while it boots a smoke stack | The CI overlays `infra/compose.smoke*.yaml` publish free ports (#340). On a branch without them, re-run once and link #340. With them, treat it as real. |
| Fails in `check_traceability` | Read the slice named in the failure. A scenario without a `- **Slice:**` line is checked as soon as any box is ticked. An unknown slice fails: add its box to `tasks.md` or fix the `Slice:` line. |
| Any other failure | Treat it as real. Send the log lines to the session. |

**Short way back after one failed local gate (#335).** Use it only when the full run finished and failed only in named tests.

1. Fix the cause and commit it.
2. Run `sh scripts/check.sh --after-tests <test>...` in the same worktree. Name every test that failed.
3. The command runs every step again, but pytest runs only those tests. It adds their coverage to the coverage of the full run. It stops while a failed test has not passed. When the fix renamed or removed a failed test, delete `.pytest_cache/v/cache/lastfailed` first.
4. Say so in the PR body: name the failed tests and the head of the full run.
5. Let CI be the uninterrupted full run. Do not start a second full local gate.

A test that fails only under parallel load can pass here. CI decides.
When the fix moves many lines in `engine/`, `diff-cover` can report wrong lines. Then trust the CI result.

### 6.3 Close-out PR

1. Tick every finished slice in `tasks.md` and in the ADR checklist in one commit.
2. Fix cross-slice doc drift: duplicate AC IDs, missing spec scenarios, stale indexes.
3. Link every follow-up issue from `tasks.md`.
4. Run `check_traceability.py` and `openspec validate --all --strict`.
5. Before you open the close-out PR, run `openspec archive <change> --yes` on a scratch branch. Fix the errors it shows, then delete the scratch branch.
6. After the close-out PR merges, run `openspec archive` for the change ([plans step 9](../plans/README.md)).

### 6.4 Procedural docs

Write release, deploy and CI steps from the workflow files and the history. Cite `file:line` for each condition, such as `STAGING_DEPLOY_ENABLED` (`.github/workflows/deploy.yml:45`). Never write them from memory: the "Cut a release" steps in [runbook.md](../runbook.md) needed three review rounds (#214).

---

## 7. Brief Template for an Implementing Session

```text
Implement LesserWords/Macy#<n> (<milestone> S<k>: <title>). This session handles #<n> only.
1. git fetch && git switch -C <branch> origin/dev. Confirm .agents/project.yaml has egress: open.
2. Read the agy survey at <path>. Open every cited file and line before you use it.
   When agent-route route says "may delegate", send these read-only surveys to agy: <surveys>.
3. Read the issue, the spec change <path>, and ADRs <list>.
4. Scope you own: <bullets from the scope map>. Not yours: <bullets and their issues>.
5. Hotspots: <counter = expected value>, migration number <nnnnnn>, AC ID <Fxx ACyy>.
6. Run all 15 items of the slice checklist in docs/guides/milestone-delivery-runbook.md §5.
7. Open a PR to dev with labels <labels> and <Closes|Part of> #<n>. Paste the checklist and the reviewer verdict.
8. Report PR URL, head SHA, checklist results and agy call count (0 needs a reason). Do not merge.
9. Same failure twice: say so. The orchestrator escalates to <next rung>.
```

When the route says `on agy`, follow the owner override in [AGENTS.md §5](../../AGENTS.md): Claude runs the checks and reviews of checklist items 3, 4, 6 and 11 to 13.

---

## 8. Lessons from M18-06

The M18-06 run had seven PRs: six merged and #206 open at the time of writing. Review rounds and follow-up issues show where the process leaked.

| PR | Slice | Review rounds | Main cause of extra rounds |
|----|-------|---------------|----------------------------|
| #199 | S3b | 3 | No e2e step; errors hidden behind the modal |
| #204 | S4 | 1 (after 2 failed CI runs) | No local DB test; ticked `tasks.md` box |
| #202 | S8a | 4 | Raising stubs; publish path untested; global DNS patch; tool-count hotspot |
| #203 | S15 | 2 (4 failed CI runs) | Raising stubs; no threat model; lock gap; docs |
| #208 | S5 | 2 | Ticked box; SSRF rebinding gap for priced local hosts |
| #210 | S8b | 2 | Unowned scope (`image_prompt`) found in review |
| #206 | S9 | 3 or more | Ticked box; stale branch; spec drift on the run cap |

Follow-up issues from the run: #200 and #211 (unowned scope), #201 (flaky test), #205, #207 and #209 (open review findings).

| Root cause | Fix in this runbook |
|------------|---------------------|
| The run prompt told sessions to write raising stubs, against reviewer invariant 11. | Slice checklist item 1; brief template step 6. |
| The pre-PR review from `AGENTS.md` §3 step 5 did not run. Review happened only after the PR. | Slice checklist item 13. |
| The "leave the box unticked" rule lived only inside one `tasks.md`. | Hotspot plan; slice checklist item 6; close-out PR. |
| Some scope bullets had no owning slice, so reviews found them late. | Scope map in Phase 1. |
| Parallel slices changed the same counters, AC IDs, migrations and lists. | Hotspot plan; checklist item 12. |
| Worktrees came from `main`, which lacked the agent-kit config. | Phase 0 steps 1–2; brief step 1. |
| Sessions could not start from turns that a background event started. | Phase 2 step 1. |
| Parallel reviewers overwrote `FETCH_HEAD`. | Section 6.1 step 1. |
| `agy` hung with `--mode plan`, refused shell tools, and misread files in parallel runs. | Run `agy` without `--mode plan`, tell it to use only file tools, and run one call at a time. |
