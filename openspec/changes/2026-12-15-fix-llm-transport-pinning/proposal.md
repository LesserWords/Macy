# Proposal

**Plan Item:** none — follow-up of #150, issue #151
**Features:** `F05`, `F17`, `F22`
**ADRs:** `ADR-008`, `ADR-016`, `ADR-031`, `ADR-047`

## Why

`#150` lets an `openai_compat` or `ollama` call run at US$ 0 only when its host resolves to local addresses. Three gaps stay open:

1. **DNS rebinding.** The `openai` client resolves the host again when it connects. A host that answers a private address at check time and a public one later runs a paid API at US$ 0.
2. **Redirects.** The client follows redirects, so a local server can send the request to a paid host.
3. **LAN proxy.** A proxy at a private address (for example LiteLLM on `192.168.x.x`) that forwards to a paid API passes the host check and runs at US$ 0.

Also, the host lookup runs before every call with no timeout beyond the system resolver and no cache.

## What Changes

- **Bounded, cached lookup:** `engine.safe_http.lookup_host(hostname)` waits at most `LOOKUP_TIMEOUT_SECONDS` (2 s) and keeps each answer for `LOOKUP_CACHE_SECONDS` (30 s). A failure or timeout gives no address, so the host is not local. `resolves_to_local_only` uses it.
- **Pinned transport:** `UniversalOpenAILLM` (and so `OllamaLLM` and the future `llm_local` port) sends requests through an `httpx2` client whose `httpcore2` network backend:
  - refuses a connection to any host other than the `base_url` host;
  - opens the socket only to an address that the same cost rule accepts, in order, so the URL, `Host` header and TLS SNI keep the name;
  - the client never follows redirects and ignores proxy environment variables.
- **Explicit free choice for private hosts:** at `unit_cost_usd = 0`, loopback hosts stay free. An RFC 1918 or ULA host needs the new setting `free_local = true` (set by an `admin`, shown with a warning in Connected Apps), else **Unknown cost**.
- **Priced hosts:** a priced endpoint that resolves to a link-local, metadata, unspecified or multicast address is refused when it connects.

## Out of Scope

- Happy-eyeballs (parallel) connects: accepted addresses are tried one after another.
- Per-token pricing (unchanged from `#150`).

## Capabilities

### New Capabilities
- None.

### Modified Capabilities
- `spend`: LLM calls connect only to checked addresses; private hosts run free only by an explicit choice.
