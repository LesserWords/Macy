# F18 — Run orchestration and scheduling

**Status:** Done (M0-09 & M1-10 delivered; AC6 pilot timing verified in M5-02) · **Milestone:** M1 · **Plan items:** M0-09, M1-10 · **ADRs:** 001, 010 · **OpenSpec capability:** `runs`

## User story
As an owner, the weekly run happens on schedule without me, I can trigger it with "Run now", and I can see where each run is and why it stopped.

## Scope
- In:
  - `runs` table;
  - stage runner (research → score → report → [gate 1] → keywords → brief → write → evaluate → [gate 2] → publish);
  - scheduler (supercronic reading `schedule_cron` in the workspace timezone);
  - Run now;
  - one active run per campaign;
  - resume after blocked or failed;
  - run history screen;
  - `run.completed` / `run.failed` events;
  - heartbeat;
  - DBOS spike (ADR-001).
- Out: parallel workers (the schema already supports them).

## Acceptance criteria
- **AC1** WHEN the schedule fires, THEN a `scheduled` run is created with a window, a snapshot of the cap, `code_version` and `pack_version`. `pack_version` is a hash of the workspace's industry pack, the format packs and the prompts (#303). When the hash cannot be computed, `pack_version` is `unavailable` and the run is still created.
- **AC2** WHEN Run now is clicked while a run is queued or running for that campaign, THEN it is refused (partial unique index).
- **AC3** WHEN a stage fails for one row, THEN the other rows continue, and the failed row can be re-run with `cli run-stage <id>`.
- **AC4** WHEN a run is blocked (missing integration or cap reached) and the cause is fixed, THEN resuming continues from the blocked stage.
- **AC5** WHEN a run completes or fails, THEN the corresponding event is emitted and a heartbeat ping is sent.
- **AC6** Pilot: the weekly run completes unattended from cron to report in under 30 minutes, 4 weeks out of 4.
- **AC7 (`M18-06` S12, #141)** WHEN an `editor` or `admin` starts **Run now** with options (`candidate_themes_count` 5–30, `research_depth`, `window_days` 1–30), THEN the run window uses `window_days` and a `run.config_snapshot` event with the actor holds the other overrides, which research, scoring and briefs read; values out of range are refused before a run is created, and the overrides never change the run or monthly cap. WHEN a member re-runs the `research` or `score` stage of a failed or blocked run (`POST /api/v1/runs/{id}/rerun`), THEN `rerun_stage` checks the monthly and run caps, refuses a run that is not the campaign's latest or that has ideas already decided at Gate 1, resumes a `cap_reached` run only strictly below its run cap, claims the run once (a second click, or another active run of the campaign, gets `409 RUN_ALREADY_ACTIVE` before any paid work), writes `run.stage_rerun` with the actor and resumes the run: `score` re-scores the run's research without collecting it again, `research` collects and then scores; a `viewer` gets `PERMISSION_DENIED` and, with `editorial-pipeline` off, `CAPABILITY_DISABLED`.
- **AC8 (#297)** WHEN a member imports a draft or ingests research after a run failed or was blocked, THEN that run can still be re-run. Ad-hoc runs do not count as the campaign's latest run. The workspace status and the weekly report use the same rule. MCP scoring without a run ID uses a queued or running run, or else the newest run of any kind; it refuses a failed or blocked run and leaves it unchanged. An ad-hoc run belongs to the newest active campaign, or to the newest campaign when none is active (#319).

## Data
`runs`, plus state columns on the pipeline tables

## Interfaces
- `pipeline.run(run_id)`
- `services.run_now(campaign_id, candidate_themes_count?, research_depth?, window_days?)` (`POST /api/v1/runs`)
- `services.rerun_stage(run_id, stage)` (`POST /api/v1/runs/{id}/rerun`)
- `cli run-week`
- `cli run-stage`

## Tests
| Seam | Test | E2E |
|---|---|---|
| pipeline | Full offline run with fakes; failure isolation; resume | — |
| db | One-active-run constraint; `SKIP LOCKED` claim with two workers | — |
| UI | Run now → report ready | **J3** |
| API + UI | Run options, Re-run stage, roles, caps, capability off (`tests/test_m18_06_runs.py`, `RunsAndCrawl.test.tsx`) | **J-STUDIO** |

## Dependencies
M0-04, F02
