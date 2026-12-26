# Design — `M18-02` Editorial reviewer

## Flow

```mermaid
flowchart LR
    W["write"] --> D["deterministic checks"] --> E["evaluate (rubric)"]
    E -- "PASS" --> S["sameness (deterministic)"] --> R["review (LLM)"]
    R -- "PASS" --> G2["Gate 2"]
    R -- "REVISION(write)" --> W
    R -- "REVISION(brief)" --> B["brief v+1"] --> W
    E -- "REVISION / REJECT" --> X["existing routing"]
    R -- "revision = 2" --> G2
```

## Decisions

1. **Review after the rubric passes, not instead of it.** The rubric already catches thin, off-brief and hallucinated drafts. The review spends tokens only on drafts that are already acceptable, and looks for the gap between acceptable and good.
2. **Isolation (`ADR-002`).** The reviewer never sees `write_blog.md` or writer reasoning, and it sees the evaluator's findings only as a list of already-fixed criteria, so it does not repeat them.
3. **Evidence-bound review.** `invented_experience` and `unsupported_claim` must quote the span. The reviewer may cite only the evidence excerpts it was given, so it can't "verify" against its own memory.
4. **The SERP digest is optional.**
   - It needs a `news_search` plugin with web results (`tinyfish`, `brave`) and an `extractor`.
   - It is limited to the top 3 results and the first 4,000 characters each, cached per keyword for 7 days. The cache is the newest `review_reports.serp_digest` row for the keyword, so it needs no extra table.
   - With no plugin, `serp_gap` and `generic_section` are skipped, and the report says so.
5. **Sameness is deterministic.** Signals come from the draft Markdown (`##` headings, first and last paragraphs), FAQ count and CTA button text. Text similarity uses character trigrams in Python, with no `pg_trgm` round-trip. It compares the latest draft of the last 10 other opportunities, so revisions of the same topic never count as repeats. Thresholds are constants in `engine/quality/sameness.py`; move them to the format rubric when an owner needs to tune them:
   - opening similarity: 0.6;
   - heading Jaccard: 0.5;
   - closing similarity: 0.6;
   - shape match: at least 3 of the last 5.
6. **Spend (`ADR-016`).**
   - The review stage checks caps before the call, like `evaluate`.
   - The default model is the `evaluate` model.
   - The SERP digest counts against `news_search` and `extractor` spend.
7. **Revision counter.** `review` and `evaluate` share the `revision` column, and the cap stays at 2.

## Data

```sql
CREATE TABLE review_reports (
  workspace_id   uuid NOT NULL,
  draft_id       uuid NOT NULL PRIMARY KEY,
  verdict        text NOT NULL CHECK (verdict IN ('pass','revision','reject')),
  findings       jsonb NOT NULL DEFAULT '[]',
  sameness       jsonb NOT NULL DEFAULT '{}',
  serp_digest    jsonb,
  reviewer_model text NOT NULL,
  prompt_version text NOT NULL,
  created_at     timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (workspace_id, draft_id) REFERENCES drafts (workspace_id, id) ON DELETE CASCADE
);
```

## Risks

- **Reviewer too strict:** it could send every draft to revision.
  - Mitigation: the 2-revision cap.
  - Calibrate with known-good and known-bad cases in `evals/`, as `evaluate` did.
- **Cost:** adds one LLM call per passing draft, plus up to 3 extractions. Shown in spend per stage.
- **False `invented_experience` on legitimate brief inputs:** the brief's owner-provided notes count as sources.

## Test Plan

- Unit tests: sameness signals and thresholds on fixture drafts, covering identical shape, varied shape, and similar openings.
- Contract tests: the review stage with the fake LLM.
  - Routing for `write`, `brief` and note findings.
  - The shared revision cap.
  - `usage_ledger` stage `review`.
  - The SERP digest skipped when no plugin is configured.
- Tenant-scoping test for `review_reports`.
- `pytest -m eval` calibration: grounded drafts pass, and drafts with invented testimonials and generic sections fail.
