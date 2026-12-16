# Design — LLM transport pinning

## Context

- `#150` added `resolves_to_local_only` and `UniversalOpenAILLM.call_cost_usd()` (`ADR-016`, `ADR-031`).
- `openai` 3.x sends requests with `httpx2`; its default client follows redirects and resolves the host itself.
- `httpcore2` takes the TLS server name from the request extension `sni_hostname`.

## Decisions

1. **One rule, two places.** `UniversalOpenAILLM._checked_addresses()` decides which addresses a call may use. `call_cost_usd()` runs it before the first request. The transport runs it again for each request and connects only to an address it returns.
2. **Cost rule.**

   | Price | Addresses | Result |
   |---|---|---|
   | `> 0` | none link-local, metadata, unspecified or multicast | allowed |
   | `0` | all loopback | allowed |
   | `0` | all loopback, RFC 1918 or ULA, and `free_local = true` | allowed |
   | any | other | refused (**Unknown cost** at price `0`) |

3. **Cache, then check again.** `lookup_host` caches answers for 30 s. Inside that time the check and the connection use the same answer. After it, a new answer goes through the same rule, so a rebound public address is refused.
4. **Same host only.** The transport compares the request host with the `base_url` host, and the client has `follow_redirects=False` and `trust_env=False`. A redirect becomes an error; no proxy from the environment can carry the request.
5. **Timeout.** `getaddrinfo` has no timeout argument, so `lookup_host` runs it in a small thread pool and waits 2 s.

```mermaid
flowchart TD
    A["structured_call"] --> B["call_cost_usd()"]
    B --> C["_checked_addresses()"]
    C -->|"refused"| R["ValueError, no request"]
    C -->|"addresses"| D["openai client"]
    D --> E["pinned transport"]
    E --> F{"request host == base_url host?"}
    F -->|"no"| R2["error, no connection"]
    F -->|"yes"| G["_checked_addresses() again (cache)"]
    G -->|"refused"| R2
    G -->|"first address"| H["connect to IP, Host and SNI = base_url host"]
```

## Risks

- **Private hosts at US$ 0 stop running** (`host.docker.internal`, Docker service names, LAN servers) until an admin sets `free_local` or a price. Mitigation: the error names both fields; this is the owner's fail-closed choice.
- **First address only.** No fallback when the first address is down. Mitigation: set the host to one address, or a later change tries each accepted address.
- **Hung resolver threads.** A timed-out lookup keeps a pool thread until the system resolver returns. The pool has 4 threads; when all hang, every lookup times out and the call is refused (fail closed).
- **Cached answer up to 30 s.** A host that moves keeps its old address for up to 30 s.
