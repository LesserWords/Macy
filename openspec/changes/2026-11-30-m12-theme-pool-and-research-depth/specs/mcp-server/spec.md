# mcp-server Delta Specification

## ADDED Requirements

### Requirement: MCP discovery, Gate 1 listing, and briefing tools expose theme pool and depth controls
The MCP server SHALL support `max_themes` (`5..30`), `research_depth` (`shallow | standard | deep`), and `limit` (capped at `30`) parameters across `macy_research_topic`, `macy_list_topics_awaiting_approval`, and `macy_get_editorial_brief` in DB, `--mock`, and `--stateless` modes, returning fallback or partial-shortlist metadata when present.

#### Scenario: MCP agent runs shallow 20-theme research and requests deep brief on selected winner
- **WHEN** an MCP client invokes `macy_research_topic(max_themes=20, research_depth="shallow")`, lists up to `20` topics via `macy_list_topics_awaiting_approval()`, and invokes `macy_get_editorial_brief(topic_id=..., research_depth="deep")`
- **THEN** discovery gathers/ranks up to `20` snippet-only candidates, listing returns up to `20` candidates with pool counts, and `macy_get_editorial_brief` hydrates the chosen document and executes a `deep` evidence brief across DB, `--mock`, and `--stateless` adapters
