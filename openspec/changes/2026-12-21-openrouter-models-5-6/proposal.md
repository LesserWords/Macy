# Proposal

**Plan Item:** none — owner order of 2026-12-21
**Features:** `F05`
**ADRs:** `ADR-007`

## Why

`anthropic/claude-opus-5.6` replaces `anthropic/claude-opus-5.5` at the same list price ($4 / $20 per million tokens).

## What Changes

- The `openrouter` defaults for `brief`, `write` and `evaluate` name `anthropic/claude-opus-5.6`.
- The guides and the spike script name Opus 5.6 and Sonnet 5.6. Measured results keep the model they were measured with.
- `prompts/image_prompt.md` aims for about 450 characters: in the live eval, 5.6 went over the 600 limit.

## Out of Scope

- Model choices that workspaces already store: no migration.

## Capabilities

### Modified Capabilities
- `integrations`: default stage models of the `openrouter` plugin.
