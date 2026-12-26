# F13 — Article writing with provenance

**Status:** Done (M4-01 in PR #32; AC4 verified in F14 / M4-02) · **Milestone:** M4 · **Plan items:** M4-01 · **ADRs:** 002, 010, 015 · **OpenSpec capability:** `writing`

## User story
As an owner, I get a blog draft in my campaign's language and brand voice, where every factual claim points to a source I can check.

## Scope
- In:
  - `ContentDraft` contract (title, meta, slug, `body_md`, FAQ, CTA, `claims[]`);
  - `draft_claims` rows;
  - revision drafts (0–2);
  - modular draft rewriting (`improve`, `simplify`, `seo_optimize`) and pass-by-value cross-brand persona adaptation (`adapt_brand`, `ADR-034`, `M11-02`).
- Out: generated images (the draft carries image slots only, `M18-06` S7), other formats (Phase 3).

## Acceptance criteria
- **AC1** WHEN a brief is final, THEN a draft at revision 0 is created and validates against `ContentDraft`.
- **AC2** WHEN the draft is stored, THEN each claim is written to `draft_claims`, and a `fact` claim without `document_id` is rejected by the database.
- **AC3** WHEN the writer is called for a revision, THEN the evaluator's findings are included and a new draft row with `revision+1` is created. Revision 3 is impossible (CHECK constraint).
- **AC4** WHEN the draft is written, THEN it is in the campaign locale (verified in F14) and follows the brand rules (verified in F14).
- **AC5** WHEN the writer calls the LLM, THEN the call is recorded in `usage_ledger` with stage `write` and a `prompt_version`.
- **AC6 (`M18-06` S7, #136)** WHEN campaign `config.image_briefs` is true (default), THEN the brief has `image_ideas` and the draft has `image_slots` within the format pack's `image_slots` limits (`blog-short` 1–2, `blog` 2–4, `blog-long` 3–6, one `hero`), with one `<!-- macy:image <id> -->` marker in `body_md` per `inline` or `diagram` slot. A slot is `{id, purpose, prompt, alt_text, aspect_ratio, style_notes, asset_url}`; its anchor is derived from `purpose` and not stored (`ADR-048`). WHEN `image_briefs` is false, THEN the writer and brief get no `image_plan` and any slots or markers the model returns are removed; the image rules in the prompts (about 200 tokens, estimated from the prompt text) and the slot schema are still sent. `asset_url` is left out of the model schema and never taken from model output: a new slot always has `asset_url: null`, and nothing sets it until `M18-06` S8, after which only `services.update_image_slot` does (`ADR-048` §6). A revision keeps the previous revision's slots unchanged (the writer gets them as `image_plan.keep_slots`), and `rewrite_draft` keeps the original slots, taking only `prompt` and `alt_text` from the model by slot id. Until `M18-06` S8 ships, Markdown exports and webhooks carry the raw markers, and each marker counts toward `word_count`.
- **AC7** WHEN a draft is imported (API, CLI, MCP, `.md` or `.pdf`), THEN it has at most 200,000 characters. A longer text, also the text of a `.md` or `.pdf` file, is refused with the message "The draft is longer than 200000 characters." Its front matter has at most 100,000 characters and 10 levels and no YAML anchors, aliases, tags or keys that occur twice. The kind of a claim is `fact`, `analysis` or `recommendation`. A source address that a caller gives has at most 2,500 bytes. A NUL character or half of a character pair is refused. `title`, `slug` and `meta_description` are plain values of at most 300, 300 and 500 characters. `source_urls` has at most 200 entries and a number has fewer than 1,000 characters. Otherwise the import stops with one validation error (`400` in the API) before any write. Only YAML front matter is read. Metadata that Macy cannot read is refused, so that notes are not published: text between the first two `---` lines that is not `name: value` lines, a first line that starts with `---` without a complete block after it (also one horizontal rule), front matter with an empty line and then text that is not indented (the closing rule can be missing), and JSON or TOML lines at the start. An empty block is left out. A complete block of `Word: text` lines is always read as metadata. The API checks the role before the text. `title: yes` and `title: no` are refused because YAML reads them as true and false; `title: 0` gives the title "0". Entries of `source_urls` that are not text are left out. A title from the first heading is cut at 300 characters. A saved draft that is over these limits must be made shorter before its export can be imported again.

## Data
`drafts`, `draft_claims`, `usage_ledger`

## Interfaces
- `production.write(brief, findings?)`
- `ContentDraft` contract

## Tests
| Seam | Test | E2E |
|---|---|---|
| LLM step | Fake LLM → draft + claims; a fact without a source → DB error surfaced | — |
| image slots | `tests/test_m18_06_image_checks.py` | `test_e2e_mode2a_mcp_http_seasonal_mofu_pipeline` |
| eval | Regression cases 6–7 | — |
| UI / pipeline | Draft exists in the chosen locale | **J5** |

## Dependencies
F12
