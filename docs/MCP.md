# Macy Model Context Protocol (MCP) Guide

This guide covers configuring, authenticating, and operating the Macy **MCP server** (`macy mcp`) across local `stdio` AI clients (**Antigravity**, **Claude Desktop**, **Claude Code**, **Cursor**) and containerized HTTPS `streamable-http` deployments behind Caddy (`ADR-027`, `F21`).

> **Related docs:**
> - VPS deployment, secrets & rotation → [Operations Runbook](runbook.md)
> - CLI, architecture boundaries & tests → [Developer & CLI Guide](guides/developer-guide.md)
> - Env variables & external credentials → [Environment Variables & External Credentials Guide](guides/environment-and-credentials.md)

---

## 1. Security & Architecture Overview

Macy enforces identical domain, tenancy, spend, and approval invariants across Studio, CLI, and MCP (`ADR-027`, `ADR-036`):

- **Services Boundary:** `engine/mcp/` imports `engine.services` and `engine.contracts` only — never `engine.db` directly (enforced by `lint-imports`).
- **Fail-Closed Authentication:**
  - `streamable-http` accepts per-user tokens (`macy_pat_...`, `macy_oauth_...`) and, optionally, one static `MCP_AUTH_TOKEN` (validated in constant time via `hmac.compare_digest` on `Authorization: Bearer <token>`). A static token needs a pinned `MCP_ACTOR_EMAIL` that tool arguments cannot override. When `MCP_AUTH_TOKEN` is unset, per-user tokens are the only method, also in `staging`/`production` (`H1-04`). Missing or invalid tokens get HTTP `401`. `GET /healthz` stays public for Docker healthchecks.
  - `stdio` resolves caller identity from explicit tool args (`actor_email` / `actor_user_id`), `MACY_USER_EMAIL`, or `MACY_ACTOR_USER_ID`. `MACY_TEST_USER_EMAIL` is forbidden in `staging`/`production`/`prod` (`FakeIdentityForbiddenError`), and `--allow-owner-fallback` is disabled by default and rejected in non-local environments.
- **No Silent Mock Fallback:** `--mock` / `MACY_MCP_STANDALONE=1` boots an isolated in-memory `acme-demo` store (`owner@example.com`) exclusively for local development and is rejected with `MOCK_FORBIDDEN` in `staging`/`production`/`prod`. Normal DB mode fails closed if PostgreSQL is unreachable.
- **Human-in-the-Loop Approvals & Staging Guard:**
  - **Gate 1 (`macy_decide_topic`):** The campaign creator, or any `admin` or `editor` when `team-collab` is on, may approve/reject `'scored'` topics, enforcing weekly `articles_per_week` caps.
  - **Gate 2 (`macy_decide_draft`) & Publish (`macy_publish_draft`):** Same rule as Gate 1; when `APP_ENV=staging`, publishing always forces `mode="draft"`. Studio's Publish dialog offers the same draft or live choice (`F16` AC7).
- **Zero `evals/` Runtime Dependency:** Claim grounding in `macy_verify_claims` executes inside runtime `engine/quality/claims.py`; `evals/` stays excluded from `infra/Dockerfile`.
- **No Raw HTTP Port Exposure in Prod:** In `infra/compose.prod.yaml`, `mcp:8765` binds only on the internal Docker network behind Caddy (`/mcp*` HTTPS reverse proxy).

---

## 2. Exposed Tools, Resources & Prompts

| Surface | Name / URI | Purpose |
|---|---|---|
| Discovery Tools | `macy_list_workspaces`, `macy_get_workspace_status` | List accessible workspaces; inspect budget caps, sources, integrations, and Gate 1/2 queues |
| Research & Gate 1 Tools | `macy_ingest_research_documents`, `macy_research_topic`, `macy_score_topics`, `macy_list_topics_awaiting_approval`, `macy_decide_topic` | Ingest SSRF-validated external docs (Agent-Driven Mode), gather configurable `5–30` source-backed research pools (`max_themes`, `research_depth=shallow\|standard\|deep`), list scored candidates (`limit <= 30`), and approve/reject Gate 1 topics |
| Drafting, Import & Quality Tools | `macy_get_editorial_brief`, `macy_generate_draft`, `macy_import_draft`, `macy_adapt_draft`, `macy_verify_claims`, `macy_evaluate_draft` | Retrieve/create SEO briefs (with optional `research_depth` override & lazy hydration; `force_regenerate` writes a new version; off with `editorial-pipeline` it fails with `CapabilityDisabled`; Studio's brief regenerate and revise have no MCP tool), draft articles with FK-linked `draft_claims`, import external `.md` drafts (Agent-Driven Mode), adapt drafts across personas by value (`adapt_brand`), verify claims, evaluate deterministic checks + rubric |
| Open-chat AI round trip | `macy_propose_draft_edit` | Store an edit your chat made as a proposal (`workspace_id`, `draft_id`, `base_revision`, `base_body_sha256`, `body_md`, optional `title`, `meta_description`, `note`; `kind=image_prompt` with `slot_id` sends a new prompt for that image slot as `body_md`, with the slot prompt hash as `base_body_sha256`). It never changes the draft, creates a revision or decides a gate. Draft Studio lists it with a diff; an editor accepts it once, or discards it. A proposal made on an older text is marked **Based on an older version** and needs a confirmation to accept. A draft that has a newer revision is refused (#221) (`M18-06`, `ADR-047`) |
| Gate 2 & Publish Tools | `macy_list_drafts_awaiting_approval`, `macy_decide_draft`, `macy_publish_draft` | Review evaluated drafts, record creator decision (`approved`/`declined`), and publish via `PublisherPort` |
| Image Asset Tool | `macy_set_image_asset` | `editor` or higher delivers an `https` image URL for one draft slot; the draft status and Gate 2 state stay as they are (`ADR-048`) |
| SEO & GEO Audit Tools | `macy_audit_url`, `macy_crawl_site` | Audit a single public URL across 7 weighted SEO/GEO categories (`A+..F`) or run a bounded BFS site crawl (`free` `20`, `paid` `50`, hard cap `200`) |
| Resources (`application/json`) | `macy://workspaces/{workspace_id}/brand`, `macy://workspaces/{workspace_id}/weekly-report`, `macy://drafts/{draft_id}/claims` | Tenant-scoped brand rules, latest weekly report, and full draft + claims + quality bundle |
| Prompt | `macy_editorial_review` | Structured Gate 2 editorial review checklist referencing brand, claims, and weekly resources |
| Prompt | `macy_ai_action` | The Send to AI prompt of a draft action (`workspace_id`, `draft_id`, `kind`, optional `instructions`, `passage` as JSON, `findings` as JSON, `slot_id` for `image_prompt`), the same text as the Studio preview, with the values to pass to `macy_propose_draft_edit`. Any member may render it; it changes nothing |

### Tool Access by Role (`H1-02`, `ADR-037`)

Every tool calls one service. The service checks the caller role against one policy table (`engine.services.ACTION_ROLES`) before it does work. A denied call returns `PERMISSION_DENIED`.

| Role | Allowed tools |
|---|---|
| `viewer` | Discovery tools, `macy_list_topics_awaiting_approval`, `macy_list_drafts_awaiting_approval`, all resources, and the prompts |
| `editor` | All `viewer` tools, plus research, scoring, ingest, Gate 1/2 decisions, brief, draft, import, adapt, claim checks, evaluation, publish, audit tools, and `macy_propose_draft_edit` |
| `admin` | All `editor` tools. Brand, source, integration, and team changes stay in the Studio UI or CLI |

---

## 3. Prerequisites & Startup Check

Before connecting a client locally:

```sh
# 1. Non-production offline mock sanity check (no database needed)
APP_ENV=development uv run macy mcp --mock --check

# 2. Local PostgreSQL sanity check (requires db + migrate running)
DATABASE_URL=postgres://app:app_secret@localhost:5432/macy?sslmode=disable \
  uv run macy mcp --check
```

Note on local `stdio` output hygiene: `macy mcp` automatically redirects Python `sys.stdout` prints and root logging handlers to `sys.stderr`, reserving the true `stdout` stream strictly for JSON-RPC frames.

### Environment Variable Reference

| Variable | Required In | Purpose |
|---|---|---|
| `DATABASE_URL` | `stdio` DB & HTTP | PostgreSQL DSN for runtime MCP store (`ServiceStoreAdapter`) |
| `APP_ENCRYPTION_KEY` | DB / HTTP publishing | Fernet key(s) needed when reading or publishing encrypted `workspace_integrations` (`http_webhook`, LLM/search plugins) |
| `MACY_USER_EMAIL` / `MACY_ACTOR_USER_ID` | `stdio` | Caller email or UUID bound to MCP operations (`users` row must exist with workspace membership) |
| `MCP_ENABLED`, `COMPOSE_PROFILES` | Compose staging/prod | Set `MCP_ENABLED=true` and `COMPOSE_PROFILES=mcp` to activate the `mcp` service and deploy smoke checks |
| `MCP_AUTH_TOKEN` | Optional, `streamable-http` | Static Bearer token (`openssl rand -hex 32`, minimum 32 chars in staging/prod; must not contain `CHANGE_ME`). Leave unset to use per-user tokens only |
| `MCP_ACTOR_EMAIL` | With `MCP_AUTH_TOKEN` | Pinned Macy user email mapped to static-token requests (must exist in `users` with workspace membership) |
| `MCP_PUBLIC_URL` | Optional, OAuth | Public HTTPS origin and OAuth issuer. Default: `https://$DOMAIN`. With neither set, OAuth stays off and MCP accepts personal access tokens only (`ADR-041`) |
| `SAFE_HTTP_TEST_ALLOW_HOSTS` | Compose E2E only | Comma-separated hostnames explicitly allowed over bridge networks when `APP_ENV=test` (never active outside tests) |

---

## 4. Client Configurations

Replace `/path/to/macy` with the absolute checkout path on your machine.

### Client Setup A — Local `stdio` (`--mock` offline demo, dev only)

Use `--mock` (`acme-demo` seeded dataset) to test tool calls and workflows without PostgreSQL or vendor API keys. Refused if `APP_ENV` is `staging`, `production`, or `prod`.

**Antigravity (`~/.gemini/antigravity/mcp_config.json`), Claude Desktop (`claude_desktop_config.json`), & Cursor (`.cursor/mcp.json`):**

```json
{
  "mcpServers": {
    "macy-mock": {
      "command": "uv",
      "args": ["--directory", "/path/to/macy", "run", "macy", "mcp", "--mock"],
      "env": {
        "APP_ENV": "development",
        "MACY_USER_EMAIL": "owner@example.com"
      }
    }
  }
}
```

**Claude Code (`.mcp.json` or CLI):**

```sh
claude mcp add macy-mock \
  -e APP_ENV=development \
  -e MACY_USER_EMAIL=owner@example.com \
  -- uv --directory /path/to/macy run macy mcp --mock
```

### Client Setup B — Local `stdio` (PostgreSQL-backed)

Connects directly to your local Compose Postgres instance (`infra/compose.yaml` + `infra/compose.override.yaml`). Pass `--allow-owner-fallback` only in local development if you want workspace-scoped calls to fall back to the workspace owner when `MACY_USER_EMAIL` is omitted.

```json
{
  "mcpServers": {
    "macy-local": {
      "command": "uv",
      "args": ["--directory", "/path/to/macy", "run", "macy", "mcp"],
      "env": {
        "APP_ENV": "development",
        "DATABASE_URL": "postgres://app:app_secret@localhost:5432/macy?sslmode=disable",
        "MACY_USER_EMAIL": "owner@example.com",
        "APP_ENCRYPTION_KEY": "<your-local-fernet-key>"
      }
    }
  }
}
```

For Claude Code:

```sh
claude mcp add macy-local \
  -e APP_ENV=development \
  -e DATABASE_URL=postgres://app:app_secret@localhost:5432/macy?sslmode=disable \
  -e MACY_USER_EMAIL=owner@example.com \
  -- uv --directory /path/to/macy run macy mcp
```

### Client Setup C — Remote HTTPS (`streamable-http` behind Caddy)

Connects to the opt-in `mcp` Compose service proxied at `https://<DOMAIN>/mcp` (`infra/Caddyfile`). Replace `<DOMAIN>` and `<MCP_AUTH_TOKEN>` with your staging/production host and secret token.

**Antigravity (`~/.gemini/antigravity/mcp_config.json`):**

```json
{
  "mcpServers": {
    "macy": {
      "serverUrl": "https://<DOMAIN>/mcp",
      "headers": {
        "Authorization": "Bearer <MCP_AUTH_TOKEN>"
      }
    }
  }
}
```

**Claude Code (`.mcp.json`):**

```json
{
  "mcpServers": {
    "macy": {
      "type": "http",
      "url": "https://<DOMAIN>/mcp",
      "headers": {
        "Authorization": "Bearer ${MCP_AUTH_TOKEN}"
      }
    }
  }
}
```

Or register directly from the shell:

```sh
claude mcp add --transport http macy "https://<DOMAIN>/mcp" \
  --header "Authorization: Bearer ${MCP_AUTH_TOKEN}"
```

**Cursor (`.cursor/mcp.json`):**

```json
{
  "mcpServers": {
    "macy": {
      "url": "https://<DOMAIN>/mcp",
      "headers": {
        "Authorization": "Bearer <MCP_AUTH_TOKEN>"
      }
    }
  }
}
```

**Claude Desktop (`claude_desktop_config.json`):**

Configure a **Custom Connector** in **Settings → Connectors** using `https://<DOMAIN>/mcp` with Bearer token `<MCP_AUTH_TOKEN>`, or bridge via `mcp-remote` if editing `claude_desktop_config.json` directly:

```json
{
  "mcpServers": {
    "macy": {
      "command": "npx",
      "args": [
        "-y",
        "mcp-remote",
        "https://<DOMAIN>/mcp",
        "--header",
        "Authorization: Bearer <MCP_AUTH_TOKEN>"
      ]
    }
  }
}
```

---

## 5. Verification & Troubleshooting

Quick curl check against a running HTTPS MCP deployment:

```sh
# 1. Expect HTTP 401 when Authorization header is missing
curl -s -o /dev/null -w '%{http_code}\n' -X POST \
  -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize"}' \
  "https://<DOMAIN>/mcp"

# 2. Full automated smoke verification (401 check + initialize + macy_list_workspaces)
MCP_AUTH_TOKEN="<token>" uv run python scripts/post_deploy_smoke.py --url "https://<DOMAIN>" --check-mcp
```

| Symptom / Error Code | Cause | Resolution |
|---|---|---|
| HTTP `401 unauthorized` on `/mcp` | Missing/mismatched `Authorization: Bearer` header or placeholder `CHANGE_ME` token | Verify client sends exact `Bearer <MCP_AUTH_TOKEN>` configured in host `.env` and restart `mcp` after token rotation |
| `AUTH_REQUIRED` in HTTP/stdio calls | `MCP_ACTOR_EMAIL` / `MACY_USER_EMAIL` not found in Postgres `users` table (or unset) | Provision user + membership via `macy add-owner <workspace-slug> <email>` |
| `MOCK_FORBIDDEN` at startup | `--mock` or `MACY_MCP_STANDALONE=1` used with `APP_ENV=staging\|production\|prod` | Remove `--mock` and configure PostgreSQL (`DATABASE_URL`) |
| `PERMISSION_DENIED` on Gate 1/2 or publish | Caller overrides `MCP_ACTOR_EMAIL`, lacks workspace membership, or is not campaign-creator `owner` | Use the creator's `MCP_ACTOR_EMAIL` / `MACY_USER_EMAIL` and verify `memberships` role is `owner` |
| `INVALID_STATE` on `macy_decide_topic` or `macy_decide_draft` | Item is not in `'scored'` (Gate 1) or draft does not belong to target workspace / expected state | Run `macy_score_topics` before Gate 1, and inspect draft state via `macy_list_drafts_awaiting_approval` |
| `BUDGET_CAP_EXCEEDED` | Workspace monthly USD spend + reservation exceeds `monthly_cap_usd` | Review spend via `macy_get_workspace_status` or raise the workspace cap in the Admin UI |
| `scripts/deploy.sh` aborts in preflight | `MCP_ENABLED=true` with missing/`CHANGE_ME` `MCP_AUTH_TOKEN` or missing `MCP_ACTOR_EMAIL` | Generate token (`openssl rand -hex 32`) and set a real `MCP_ACTOR_EMAIL` in `.env` |

---

## 6. Two-Speed Research & Brief Loop (`ADR-035`)

Use this two-speed flow to keep research fast and focused:
1. Run `macy_research_topic` with a wide `themes` count (`5` to `30`) and `depth="shallow"` (or `"standard"`).
2. Read the shortlist with `macy_list_topics_awaiting_approval` and review scores, evidence, and freshness.
3. Approve only the winners with `macy_decide_topic`. Reject duplicates or weak stories.
4. Generate the full brief with `macy_get_editorial_brief` and override `depth="deep"` when an approved theme needs extra evidence.

```mermaid
sequenceDiagram
    participant Client as MCP Client
    participant Macy as Macy MCP Server
    Client->>Macy: macy_research_topic (themes=20, depth="shallow")
    Macy-->>Client: 20 scored candidates (lightweight evidence)
    Client->>Macy: macy_decide_topic (approve winners, reject rest)
    Macy-->>Client: Approved topics saved
    Client->>Macy: macy_get_editorial_brief (depth="deep")
    Macy-->>Client: Full brief with hydrated facts and sources
```

> [!TIP]
> See [Theme Pool & Research Depth Visual Guide](guides/theme-pool-and-research-depth.md) for Web UI, CLI, and MCP walkthroughs and cost-control tips.

---

## 7. Agent-Driven Mode: External Agent Compliance Loop (`macy_ingest_research_documents` + `macy_import_draft`)

Macy supports **Agent-Driven Mode** (an external AI agent conducts search/writing and uses Macy as the Editorial Compliance & Gate 2 Pipeline):

1. **Interactive Clients (Antigravity, Claude Code, Cursor):**
   - Call `macy_ingest_research_documents(workspace_id, topic, documents)` to register SSRF-validated external sources (`documents` + `research_records`). A document that the workspace already stores does not change; `reused_document_ids` lists it, and `reused_documents` gives its `fetch_status` and `date_status`. An address has at most 2,500 bytes; the error gives the position of a longer address in `documents`, and nothing is stored.
   - Read `entry_warnings`. Each item has the position of the entry in your call (`index`, from 0) and a `reason`:
     - `same_address`: an earlier entry has the same address, so the text of this entry was not stored.
     - `record_kept`: the run already has a record for the address, so the text of this entry was not stored.
     - `not_scorable`: scoring leaves this record out, because Macy could not fetch the stored document, its date is not verified, or the record failed.
     - A new ingested document has `fetch_status = not_fetched` and `date_status = unverified`. A missing date stays empty. A draft that cites it gets a warning at Gate 2.
   - An entry without a warning can still give no idea: scoring also skips a story that matches a rejected idea or a published article, and stops at the theme limit of the campaign.
   - Pass the returned `run_id` to `macy_score_topics` and `macy_list_topics_awaiting_approval`. Without it:
     - `macy_score_topics` uses a queued or running run, or else the newest run of any kind. If that run is failed or blocked, it refuses: re-run that run. Scoring a failed or blocked run by `run_id` completes it, and it cannot be re-run afterwards.
     - `macy_list_topics_awaiting_approval` lists the open ideas of the newest weekly run that has any. It lists the ideas of an ingest or import only when no weekly run has open ideas.
   - Call `macy_import_draft(workspace_id, body_md=..., format_slug="blog-short"|"blog"|"blog-long", deterministic_only=True)` (or `file_path` on `stdio` transport; `streamable-http` requires `body_md`). `macy_adapt_draft` reads the addresses from the `source_urls` front matter of the draft and stores them as documents; its result names each one that was already stored in `reused_document_ids` and `reused_documents`. A stored status counts in the `cited_urls_fetched` and `source_freshness` checks, except `not_fetched`: such a source skips both and gives the warning `sources_checked_by_macy`.
   - If `verdict == "REVISION"`, inspect `findings` (e.g. `word_count`, `prohibited_phrases`, `primary_keyword_placement`; an LLM finding may carry `quote`, the exact passage it is about, `ADR-048`), revise the Markdown, and call `macy_import_draft` with the returned `brief_id` (`revision 1..2`).
   - Call `macy_evaluate_draft(workspace_id, draft_id, deterministic_only=...)` and halt at Gate 2 (`macy_decide_draft`) for owner approval.

2. **Headless Strands Agents Runner (`scripts/compliance_agent.py`):**
   ```sh
   uv sync --extra agent
   uv run python scripts/compliance_agent.py \
     --workspace-id 01900000-0000-7000-8000-000000000101 \
     --topic "Gestao de estoque em oticas" \
     --format blog-short \
     --mock
   ```

---

## 8. URL & Site SEO/GEO Audits over MCP (`macy_audit_url` + `macy_crawl_site`)

AI clients can trigger CMS-agnostic technical SEO + GEO audits across WordPress, Webflow, headless CMSs, or custom sites directly over MCP:
- **`macy_audit_url(workspace_id, url, check_external=False)`:** Fetches the public URL via `safe_http` and scores all 7 categories (`onpage`, `performance`, `usability`, `security`, `links`, `social`, `ai`/GEO), returning the weighted `0–100` score, `A+..F` letter grade, category breakdown, and persisted audit record ID (`audit_pages`).
- **`macy_crawl_site(workspace_id, start_url, max_pages=None, plan="free")`:** Runs a bounded BFS site crawl respecting `robots.txt`, `max_pages` plan caps (`20` free, `50` paid, hard cap `200`), and multipage detectors (broken internal/external links, redirect chains, duplicate titles/meta descriptions, and orphan sitemap pages), persisting results to `site_audits` and `audit_pages`.

---

## 9. Zero-DB Stateless `stdio` MCP Mode (`--stateless`, Path B, `M7`)

Run Macy as a pure local compliance and SEO audit MCP server without PostgreSQL or Docker:

```sh
macy mcp --transport stdio --stateless --check
macy mcp --transport stdio --stateless
```

Stateless mode exposes `macy_audit_url`, `macy_crawl_site`, `macy_evaluate_draft`, `macy_import_draft`, and `macy_adapt_draft` backed by `StatelessStoreAdapter`. Stateless `macy_adapt_draft` needs `offline: true`: a priced LLM needs a workspace for spend caps (`ADR-016`). Capability-disabled workspace tools automatically return `-32004 CAPABILITY_DISABLED`. The services check the same flag (`ADR-042`), so the Studio API and CLI refuse the same calls.

---

## 10. Remote OAuth 2.1 Connectors & Per-User PATs (`remote-mcp`, `ADR-038`)

Enable `remote-mcp` in your workspace switchboard so marketers can connect Claude, ChatGPT, Antigravity, or Cursor over HTTPS `streamable-http` without editing shared `.env` tokens. The Team stack enables `remote-mcp` by default.

> **Reference:** [ADR-040](adr/ADR-040-unified-identity-and-oauth-authorization-server.md) · [ADR-041](adr/ADR-041-studio-serving-topology.md) · [H1-04](plans/H1.md#h1-04)

- **Issuer:** `MCP_PUBLIC_URL`, else `https://$DOMAIN`. A plain `http://` issuer stops startup (loopback hosts are allowed for local tests).
- **Authorization server:** The `studio` service serves `/oauth/*` and `/.well-known/oauth-authorization-server`.
- **Resource server:** The `mcp` service serves `/mcp` and `/.well-known/oauth-protected-resource`. Caddy routes each path to its service.
- **Solo Pocket (`--profile mcp`):** No public HTTPS origin, so OAuth stays off. Use personal access tokens on `http://localhost:8765/mcp`.

```mermaid
sequenceDiagram
    participant Client as Marketer AI Client
    participant MCP as Macy HTTP (/mcp)
    participant Auth as Studio OAuth 2.1 (/oauth/*)
    Client->>MCP: POST /mcp (No token)
    MCP-->>Client: 401 + WWW-Authenticate (RFC 9728 URL)
    Client->>MCP: GET /.well-known/oauth-protected-resource
    Client->>Auth: GET /.well-known/oauth-authorization-server
    Client->>Auth: POST /oauth/register (HTTPS or loopback URI)
    Client->>Auth: GET /oauth/authorize (PKCE S256)
    Auth-->>Client: Redirect to /oauth/consent
    Client->>Auth: Studio session (sign in if needed), check client name + redirect host, pick workspace
    Auth-->>Client: Single-use code
    Client->>Auth: POST /oauth/token (code + code_verifier)
    Auth-->>Client: Scoped macy_oauth_... + refresh token
    Client->>MCP: POST /mcp (Bearer macy_oauth_...)
```

<details>
<summary>Walkthrough: Connect Claude.ai or ChatGPT (Zero JSON)</summary>

1. Open your AI client's **Custom Connectors** settings.
2. Paste `https://your-domain/mcp` as the remote server URL.
3. Click **Connect**.
4. If you are not signed in to Macy Studio, sign in. Studio returns you to `/oauth/consent`.
5. Check the app name and the redirect host. Pick a workspace and click **Approve & Connect**. The consent page never asks for a password (`H1-05`, `ADR-040`).

</details>

<details>
<summary>Walkthrough: Connect Antigravity or Cursor with a Personal Access Token (`macy_pat_...`)</summary>

1. Create a per-user `macy_pat_...` token in your workspace.
2. Add `Authorization: Bearer macy_pat_...` to your remote HTTP MCP client config.
3. Revoke the token anytime to block further `/mcp` calls with HTTP `401`.

</details>

| Symptom | Cause | Fix |
|---|---|---|
| `401 Unauthorized` on `/mcp` | Token revoked, expired, or `remote-mcp` disabled | Enable `remote-mcp` and issue a fresh token or re-authorize via OAuth |
| `400 invalid_redirect_uri` on `/oauth/register` | Callback uses plain `http://` non-loopback or private IP | Use `https://` public URLs or `http://localhost` / `http://127.0.0.1` |
| `PERMISSION_DENIED` on tool call | Caller role is `viewer` or workspace differs from token | Grant `editor` / `admin` role or connect to the matching workspace |
| `/oauth/consent` opens Studio sign-in | No Studio session | Sign in; Studio returns you to the consent page |
| `400` "Connection request expired" on consent | Request unknown or older than 10 minutes | Start the connection again from the AI app |
| `400` "Workspace … not found" or "remote-mcp is disabled" on consent | Wrong workspace, not a member, or capability off | Pick a workspace you belong to; an `admin` enables `remote-mcp` |
| `403` "Security token expired" on consent | CSRF cookie missing or changed | Reload the consent page and approve again |
| `400 invalid_grant` on refresh, then all tokens stop | An old (already rotated) refresh token was replayed, so the whole grant was revoked (`H1-05`) | Connect the app again; check where the old token leaked |
