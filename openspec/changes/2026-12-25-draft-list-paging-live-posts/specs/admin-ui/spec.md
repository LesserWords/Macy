## ADDED Requirements

### Requirement: Published posts counts hold only live posts
Studio SHALL count as published posts only the publications with status `published` that were not sent in draft mode. The publication rows that the list returns SHALL NOT change.

#### Scenario: One live post and one sent as draft
- **WHEN** a workspace has one live post and one post sent in draft mode
- **THEN** the Home checklist and the Settings card say one published post
- **Slice:** S1
- **Tests:** `tests/test_studio_draft_list_api.py::test_publications_route_counts_only_live_posts`, `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_long_lists`, `web/src/__tests__/DraftPaging.test.tsx`

### Requirement: The draft list is paged and holds list fields only
`GET /api/v1/drafts` SHALL return only list fields, 50 drafts by default in a stable order, and SHALL report the total and the count of each status. Studio SHALL fetch more drafts only on **Show more**.

#### Scenario: List fields
- **WHEN** a member reads the draft list
- **THEN** each item has its id, status, title, dates and publication mode, and no draft text or quality details
- **Slice:** S2
- **Tests:** `tests/test_studio_draft_list_api.py::test_draft_list_items_hold_only_list_fields`

#### Scenario: Show more
- **WHEN** a workspace has more than 50 drafts and the person clicks **Show more**
- **THEN** the next drafts appear in the same order, and an action that reloads the list keeps them
- **Slice:** S2
- **Tests:** `tests/test_studio_draft_list_api.py::test_draft_list_pages_fifty_and_breaks_ties_by_id`, `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_long_lists`, `web/src/__tests__/DraftPaging.test.tsx`

#### Scenario: Show more in progress or failed
- **WHEN** **Show more** is loading or fails
- **THEN** Studio says so next to the button, sends no second request while it loads, and then moves focus from the button to the first new card
- **Slice:** S2
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_long_lists`, `web/src/__tests__/DraftPaging.test.tsx`

#### Scenario: Drafts below the page
- **WHEN** drafts are below the loaded page
- **THEN** Home lane counts and first cards and the waiting count still include them, and each waiting draft gets its `draft.awaiting_approval` event
- **Slice:** S2
- **Tests:** `tests/test_studio_draft_list_api.py::test_draft_list_counts_and_heads_reach_every_status_below_the_page`, `web/src/__tests__/DraftPaging.test.tsx`
