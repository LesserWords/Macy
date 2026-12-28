# F14 — Quality evaluation and revision loop

**Status:** Done (M4-02 AC1, AC5 in PR #33; M4-03 AC2–AC4, AC6 delivered) · **Milestone:** M4 · **Plan items:** M4-02, M4-03 · **ADRs:** 002, 025 · **OpenSpec capability:** `quality`

## User story
As an owner, every draft is checked by code and by an independent evaluator before I see it. Problems go back to the step that caused them, at most twice.

## Scope
- In:
  - Deterministic checks:
    - every fact claim has a source;
    - source dates fall inside the freshness window;
    - cited URLs were fetched successfully;
    - the primary keyword appears in the title, H1 and meta;
    - meta length and slug format are valid;
    - no prohibited brand phrases;
    - CTA intensity is within the campaign limit;
    - the language matches the campaign (lingua-py);
    - cross-domain adaptation uniqueness (`check_adaptation_uniqueness`, `ADR-034`, `M11-02`).
  - LLM evaluator with the format rubric.
  - Verdicts PASS / REVISION / REJECT.
  - Routing to brief, write or research.
  - Regression cases 6–7.
  - Editorial review stage (`M18-02`): after a PASS, an isolated reviewer (`prompts/review.md`) looks for invented experience, unsupported claims, generic sections, gaps against the top search results and voice drift. A deterministic sameness check compares the draft with the latest drafts of other topics in the same workspace.
- Out: human-in-the-loop edits inside the evaluator.

## Acceptance criteria
- **AC1** WHEN a draft is evaluated, THEN the deterministic checks run first. Any critical failure gives REVISION without an LLM call. The banned-phrase check also reads image alt text (#302). When that alt text is the only critical failure, the draft goes to the person with the finding and no rewrite, because a revision keeps the image slots.
- **AC2** WHEN the deterministic checks pass, THEN the LLM evaluator returns a `QualityReport` with per-criterion findings, each naming a `responsible_module`.
- **AC3** WHEN the verdict is REVISION and findings name `brief`, THEN a new brief version is created. If they name `write`, a new draft revision is created. If they name `research`, the topic goes back to the pool (REJECT); an idea that a draft import created stays decided (#297).
- **AC4** WHEN a draft at revision 2 still fails, THEN it is surfaced to the owner as-is, with its findings.
- **AC5** WHEN the draft language detected by lingua-py ≠ the campaign language, THEN the check fails.
- **AC6** WHEN the evaluator runs, THEN it never receives the writer's prompt or reasoning.
- **AC7 (`M18-02`)** WHEN a draft passes the rubric, THEN the review stage runs and stores a `review_reports` row. Its critical and major findings route like evaluator findings and share the 2-revision cap. Without a search plugin, the SERP digest is skipped and so are `serp_gap` and `generic_section`.
- **AC8 (`M18-02`)** WHEN a draft has the same shape as at least 3 of the last 5 drafts, or its opening, headings or closing are too similar to a recent draft, THEN a `structure_repeat` finding routes to `brief`.
- **AC9 (`M18-06` S2, `ADR-048`)** WHEN the evaluator or the reviewer emits a finding about one passage, THEN the finding carries an optional `quote`: that passage as the reader sees it, without Markdown syntax (`schema_version` stays 1). When `quote` is empty, consumers read the leading `"…"` of `detail`.
- **AC10 (`M18-06` S7, #136)** WHEN a draft has image slots, or its brief has `image_ideas`, THEN `checks.run` adds the `minor` checks `image_alt_text` (1–125 characters, not equal to the prompt), `image_slot_count` (format pack limits and one `hero`), `image_anchor` (IDs match `^[a-z0-9-]{1,32}$` and are unique; each `inline`/`diagram` slot has exactly one marker; no marker without such a slot) and `image_aspect_ratio` (16:9, 4:3, 3:2, 1:1, 9:16). They never change the verdict, and they are skipped when the campaign `image_briefs` switch is off. The evaluator and reviewer inputs include `image_slots`.
- **AC11 (#296)** WHEN a draft cites a source with `fetch_status = not_fetched`, THEN the freshness and fetched checks leave it out, and the `minor` warning `sources_checked_by_macy` names it. The warning never changes the verdict or the route. The evaluate prompt tells the judge what `not_fetched` means, and that it alone never lowers the score (#347).
- **AC12** WHEN an evaluation stops with an error before its final status is saved, THEN the draft goes back to `draft`, and a person can edit it or evaluate it again. If the database connection is lost too, the draft stays `evaluating` and the log names it.

## Data
`quality_reports` (1:1 per draft revision), `review_reports` (1:1 per reviewed revision: findings, human-input notes, sameness signals, cached SERP digest), `drafts.status`

## Interfaces
- `quality.checks.run(draft)`
- `quality.evaluate(draft, brief, evidence, rubric)`
- `QualityReport` contract

## Tests
| Seam | Test | E2E |
|---|---|---|
| core | Each deterministic check (Hypothesis for slug/meta/keyword rules) | — |
| LLM step | Routing matrix with a fake evaluator | — |
| eval | Regression cases 6–7, including known-bad drafts | — |
| UI / pipeline | `QualityReport` verdict present; revision loop ≤ 2 | **J5** |
| review | `tests/test_m18_02_review.py`, `tests/test_m18_02_sameness.py` | — |

## Dependencies
F13
