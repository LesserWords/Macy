# Proposal

**Plan Item:** none — issues #305, #306, #308 and #310
**Features:** `F19`
**ADRs:** `ADR-044`, `ADR-047`

## Why

A person can lose work in Draft Studio, or approve text that is not the text on screen. Drafts that need work are missing from the lists. A post saved as a draft at the destination reads as published. A broken pasted answer is offered as the new article.

## What Changes

- Studio asks before a person leaves a draft with unsaved changes.
- While there are unsaved changes, every action that changes the draft status or replaces its text is disabled, and Studio says why. **Discard changes** is new.
- The draft list shows the latest revision of each idea in every status, with no cut at 30.
- A post sent in draft mode reads **Sent as draft**, not **Published**.
- A pasted answer that is broken JSON gives an error and no preview.

## Out of Scope

- One-click approval (F15 AC10) and what **Approve** does (UX-01).
- The list that MCP and the weekly report use.

## Capabilities

### Modified Capabilities
- `admin-ui`: draft safety in Draft Studio, the draft list and the publication words.
