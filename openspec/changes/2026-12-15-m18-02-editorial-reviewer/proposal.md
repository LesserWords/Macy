# Proposal

**Plan Item:** `M18-02` — Editorial reviewer stage and batch sameness check
**Issue:** #116
**Features:** `F13`, `F14`, `F15`
**ADRs:** `ADR-002`, `ADR-016`

## Why

Drafts can pass every current check and still be weak content. Today a draft goes through:
1. deterministic checks;
2. the isolated rubric evaluator;
3. claim verification.

None of these checks whether a draft:
- **invents experience:** customer stories, quotes, "we saw in our stores";
- **only repeats what the top-ranking pages already say;**
- **lacks first-hand material:** interviews, cases, own data;
- **reads like the workspace's other drafts:** same section count, same FAQ block, same opening and the same call to action.

A batch of 30 drafts produced across six brands in one week passed Macy, yet had identical shape (7–9 H2s, exactly 3 FAQ, the same soft CTA). Those drafts were written by an outside agent and imported, not by Macy's own pipeline. The competitor pages for the same keywords had a median of about 1,600 words, named authors and lead magnets.

## What Changes

- **New LLM stage `review`.** It runs after `evaluate` returns `PASS` and before Gate 2.
  - It uses `prompts/review.md` and its own per-stage model, records `usage_ledger` rows with `stage = 'review'`, and stays isolated from the writer prompt and reasoning (`ADR-002`).
  - Its inputs are:
    - the draft;
    - the brief;
    - the claim provenance (`draft_claims` and evidence excerpts);
    - the brand voice and prohibited claims;
    - a SERP digest for the primary keyword: titles, H2s and word counts of the top results, from the workspace `news_search` and `extractor` plugins, and skipped when none is configured;
    - the sameness report.
  - It returns a `ReviewReport` with a verdict and findings. Each finding has a criterion, a severity, a quoted span and a `responsible_module`.
- **Review criteria:**

  | Criterion | Severity | Routed to |
  |---|---|---|
  | `invented_experience`: testimonial, quote, case or first-person store experience not present in sources or brief inputs | critical | `write` |
  | `unsupported_claim`: factual statement, number or named source without a `draft_claims` link | critical | `write` |
  | `generic_section`: a section that only restates what the SERP digest pages say, with no specific example, step or data | major | `write` |
  | `serp_gap`: a subtopic that at least 2 of the top 3 results cover and the draft omits | major | `brief` |
  | `structure_repeat`: from the sameness report | major | `brief` |
  | `voice_drift`: off the brand voice or persona | minor | `write` |
  | `human_input_notes`: no first-hand material is available for a claim the topic needs | note | owner (shown at Gate 2, never routed) |

- **Batch sameness check:** `engine/quality/sameness.py`, deterministic, with no LLM call and no spend.
  - It compares a draft with the last 10 drafts of the same workspace on these signals:
    - H2 count;
    - FAQ count;
    - CTA text;
    - opening-sentence trigram similarity;
    - heading-set Jaccard similarity;
    - closing-paragraph similarity.
  - It reports `structure_repeat` when the draft matches at least 3 of the last 5 drafts on shape, or when any text similarity is over its threshold. Thresholds are constants in the module.
- **Routing:**
  - Review findings use the existing routing and the existing 2-revision cap (one shared counter with `evaluate`).
  - At the cap, the draft reaches Gate 2 with its review findings shown.
- **Storage:** a new table `review_reports`, 1:1 per draft revision, with the same tenant composite FK as `quality_reports`.
- **Studio:** Gate 2 shows the review findings and `human_input_notes` notes next to the quality report.

## Out of Scope

- Sameness across workspaces (sibling brands). It needs an owner-level cross-workspace read; this is a follow-up.
- A library of owner-supplied interviews and quotes ("human inputs") that the writer can use. The reviewer only flags their absence (`human_input_notes`).
- Rewriting by the reviewer. It reports; the existing `write` and `brief` stages revise.
- Any change to the rubric evaluator or claim verification.

## Capabilities

### New Capabilities
- None.

### Modified Capabilities
- `quality`: editorial review stage, sameness check, `review_reports`.
