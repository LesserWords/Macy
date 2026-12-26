# Proposal

**Plan Item:** none — bug fixes #301, #302, #303, #317
**Features:** `F04`, `F12`, `F14`, `F18`
**ADRs:** `ADR-043`

## Why

An unknown or broken format pack silently becomes a blog pack. The banned-phrase check does not read image alt text. A run does not record which pack content it used. A source switch can undo an edit made at the same moment.

## What Changes

- A brief with an unknown or invalid format pack is refused with the known formats or the validation problem. There is no built-in fallback.
- The banned-phrase check reads each image slot's `alt_text`. It does not read the image `prompt`, which is not published.
- Draft import, adaptation, the stateless check and evaluation refuse an invalid format pack before any model call or status change. The write preview does the same.
- A brief revision keeps the format, funnel stage and research depth.
- A banned phrase in alt text alone sends the draft to the person, with no rewrite.
- Each new run stores a hash of the workspace's industry pack, the format packs and the prompts.
- A source switch reads the row with a lock in the write transaction.

## Capabilities

### Modified Capabilities
- `writing`: an unknown or invalid format pack is an error.
- `quality`: alt text is checked.
- `runs`: the pack version of each run.
- `sources`: a switch keeps a concurrent edit.
