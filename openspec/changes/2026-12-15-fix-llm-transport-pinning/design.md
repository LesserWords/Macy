# Design — LLM transport pinning

## Context

- `#150` added `resolves_to_local_only` and `UniversalOpenAILLM.call_cost_usd()` (`ADR-016`, `ADR-031`).
- `openai` 3.x sends requests with `httpx2`; its default client follows redirects and resolves the host itself.
- `httpcore2` takes the TLS server name from the request extension `sni_hostname`.

## Decisions

1. **One rule, two places.** `UniversalOpenAILLM._checked_addresses()` decides which addresses a call may use. `call_cost_usd()` runs it before the first request at price `0`. The network backend runs it again for each new connection and opens the socket only to an address it returns. A priced call does no lookup before the request (tests and cassettes need no DNS); the backend checks it.
2. **Cost rule.**

   | Price | Addresses | Result |
   |---|---|---|
   | `> 0` | none link-local, metadata, unspecified or multicast | allowed |
   | `0` | all loopback | allowed |
   | `0` | all loopback, RFC 1918 or ULA, and `free_local = true` | allowed |
   | any | other | refused (**Unknown cost** at price `0`) |

3. **Cache, then check again.** `lookup_host` caches answers for 30 s. Inside that time the check and the connection use the same answer. After it, a new answer goes through the same rule, so a rebound public address is refused.
4. **Same host only.** The backend compares the connection host with the `base_url` host, and the client has `follow_redirects=False` and `trust_env=False`. A redirect becomes an error; no proxy from the environment can carry the request.
5. **Timeout.** `getaddrinfo` has no timeout argument, so `lookup_host` runs it in a small thread pool and waits 2 s.
6. **Pin below the URL.** `httpx2.HTTPTransport` takes no network backend, so the adapter sets the pool's `_network_backend`. The URL keeps the name, so `vcrpy` cassettes, logs and TLS checks are unchanged. The pinning tests fail if `httpcore2` drops that attribute.
7. **Address order.** `localhost` often resolves to `::1` first while Ollama listens on `127.0.0.1`, so a connect error moves on to the next accepted address.

```mermaid
flowchart TD
    A["structured_call"] --> B["call_cost_usd()"]
    B --> C["_checked_addresses()"]
    C -->|"refused"| R["ValueError, no request"]
    C -->|"addresses"| D["openai client"]
    D --> E["pinned network backend"]
    E --> F{"connection host == base_url host?"}
    F -->|"no"| R2["error, no connection"]
    F -->|"yes"| G["_checked_addresses() again (cache)"]
    G -->|"refused"| R2
    G -->|"addresses, in order"| H["socket to IP; URL, Host and SNI keep the name"]
```

## Risks

- **Private hosts at US$ 0 stop running** (`host.docker.internal`, Docker service names, LAN servers) until an admin sets `free_local` or a price. Mitigation: the error names both fields; this is the owner's fail-closed choice.
- **Private attribute.** `_network_backend` is not public `httpcore2` API. Mitigation: `httpcore2` is pinned in `uv.lock`, and the pinning tests fail on a change.
- **Serial connects.** Accepted addresses are tried one at a time, so a dead first address costs one connect timeout.
- **Hung resolver threads.** A timed-out lookup keeps a pool thread until the system resolver returns. The pool has 4 threads; when all hang, every lookup times out and the call is refused (fail closed).
- **Cached answer up to 30 s.** A host that moves keeps its old address for up to 30 s.
