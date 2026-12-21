# admin-ui Delta Specification

## ADDED Requirements

### Requirement: Approving a Quick-check-only draft asks for confirmation
`web/` SHALL ask for one explicit confirmation before it sends the approval of a Gate 2 draft that has no rubric score (it passed only the free Quick check), from **Approve** and from **Approve & next**. The dialog SHALL say that the draft has no AI review. A scored draft SHALL keep the one-click approval.

#### Scenario: Editor approves a Quick-check-only draft
- **WHEN** an editor chooses **Approve** or **Approve & next** on a draft with no rubric score
- **THEN** a dialog **Approve without AI review?** opens and nothing is sent; **Approve anyway** sends the approval once, **Cancel** sends nothing
- **Tests:** `web/src/__tests__/DraftStudioGate2.test.tsx`

#### Scenario: Editor approves a scored draft
- **WHEN** an editor chooses **Approve** on a draft with a rubric score
- **THEN** the approval is sent at once, with no dialog
- **Tests:** `web/src/__tests__/DraftStudioGate2.test.tsx`
