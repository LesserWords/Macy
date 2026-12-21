# Proposal

**Plan Item:** none — owner decision tracked in #229
**Features:** `F15`
**ADRs:** none

## Why

A draft that passed only the free **Quick check** reaches Gate 2 with no rubric score. Approving a draft queues its publication when a publisher is connected, so one click on **Approve** can publish a post nobody had AI-reviewed. The owner keeps the free path to Gate 2 but wants one explicit confirmation on it.

## What Changes

- In Draft Studio, **Approve** and **Approve & next** on a draft with no rubric score (Quick check only) open a confirmation dialog that says the draft has no AI review. The decision is sent only after **Approve anyway**; **Cancel** sends nothing.
- A scored draft keeps the one-click **Approve**.

## Out of Scope

- The `/decide` API, MCP and CLI approvals are unchanged: the confirmation is a Studio safeguard, not a server rule.
- Blocking Quick-check-only drafts from Gate 2.

## Capabilities

### Modified Capabilities
- `admin-ui`: Gate 2 approval of a Quick-check-only draft asks for confirmation.
