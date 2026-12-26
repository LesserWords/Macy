# F08 — Deduplication and content inventory

**Status:** Done (M1-09 & M2-05 delivered in PR #26) · **Milestone:** M1 (dedup), M2 (inventory import) · **Plan items:** M1-09, M2-05 · **ADRs:** 003, 010 · **OpenSpec capability:** `research`

## User story
As an owner, I never see the same story twice in a report, and the engine never proposes a topic my blog has already covered.

## Scope
- In:
  - exact dedup by canonical URL;
  - near-duplicate dedup by `pg_trgm` title similarity within the window;
  - "already covered" check against `publications`;
  - `cli.py import-sitemap <url>` to import existing blog articles (scope change S2);
  - Studio **Settings › Published posts** lists `publications` and imports a sitemap (`M18-06` S13, #142).
- Out: semantic (embedding) dedup.

## Acceptance criteria
- **AC1** WHEN two records share a canonical URL, THEN only one document exists.
- **AC2** WHEN two records' titles have trigram similarity ≥ the threshold (confirmed at `0.60`, validated against a labelled sample of 30 title pairs across pt-BR and en-US in `tests/test_research.py`) within 14 days, THEN the later one is `duplicate` with `duplicate_of` set.
- **AC3** WHEN `import-sitemap` runs on the Acme blog sitemap, THEN each article becomes a `publications` row (`mode='live'`, url, title, date). Re-running it creates no duplicates.
- **AC3b (`M18-06` S13, #142)** WHEN an admin imports a sitemap in Studio, THEN the API fetches it in production mode only: HTTPS, no private, link-local or metadata address, and no local file, refused before any fetch. Editors and viewers cannot import; every member can list the workspace's own publications, without the publisher's raw response. One import is bounded: at most 50 child sitemaps in total, all on the sitemap's own host, 5,000 URLs, 200 page-title fetches (also only on that host) and 120 seconds, checked again on each read of a response body; title search reads only the first 64 KiB of a page; network failures return `502 SITEMAP_FETCH_FAILED`. An import never overwrites a row from a real publisher, and a real publication of the same URL replaces the imported row.
- **AC3c (#278)** WHEN a sitemap import succeeds, THEN a `settings.changed` event holds the sitemap host and the result counts. Errors and logs name the host only.
- **AC3d (#323)** WHEN Studio counts published posts (**Home** checklist, **Settings** card), THEN it counts only `published` rows that were not sent in draft mode (`live` in `GET /api/v1/publications`). The rows that the list returns do not change.
- **AC4** WHEN an opportunity is similar to an existing publication above the threshold, THEN it is flagged "already covered" in the report.
- **AC5** WHEN 20 records are manually sampled after a 14-day run, THEN duplicates are merged and no distinct stories are merged wrongly.

## Data
`documents.title` (GIN trigram index), `research_records.duplicate_of`, `publications`

## Interfaces
- `research.dedup(run)`
- `cli import-sitemap`
- `GET /api/v1/publications`, `POST /api/v1/admin/publications/import-sitemap {url, fetch_titles}` (admin)

## Tests
| Seam | Test | E2E |
|---|---|---|
| core | Labelled fixture pairs (duplicate / not duplicate) | — |
| CLI | Sitemap fixture import is idempotent | — |
| API | Admin-only import in production mode, private and local targets refused, list scoped | — (`tests/test_m18_06_sitemap.py`) |
| pipeline | Already-covered flag appears in the report | J3 (assert flag) |

## Dependencies
F07
