# spend Delta Specification

## ADDED Requirements

### Requirement: LLM calls connect only to checked addresses
The system SHALL send `openai_compat` and `ollama` requests only to an address of the `base_url` host that the cost rule accepted, with the original `Host` header and TLS server name. It SHALL NOT follow redirects, SHALL refuse a request to any other host, and SHALL NOT use proxy environment variables (`ADR-016`, `ADR-031`).

#### Scenario: DNS changes inside the cache time
- **WHEN** the host resolves to `127.0.0.1` for the check and to a public address afterwards
- **THEN** the request still goes to `127.0.0.1` with `Host` set to the `base_url` host, and the host is resolved once
- **Tests:** `tests/test_llm_transport_pinning.py::test_call_connects_to_the_checked_address_after_dns_changes`

#### Scenario: DNS rebinding after the cache expires
- **WHEN** the cached answer has expired and the host now resolves to a public address at price `0`
- **THEN** the request is refused with **Unknown cost** and no connection is made
- **Tests:** `tests/test_llm_transport_pinning.py::test_rebinding_after_the_cache_expires_is_refused`

#### Scenario: Redirect to another host
- **WHEN** the endpoint answers `302` to a different host, priced or not
- **THEN** the call fails, and the other host is never resolved or contacted
- **Tests:** `tests/test_llm_transport_pinning.py::test_redirect_to_a_public_host_is_not_followed`, `tests/test_llm_transport_pinning.py::test_connection_to_another_host_is_refused_even_when_redirects_are_followed`

#### Scenario: Name with several loopback addresses
- **WHEN** `localhost` resolves to `::1` first and the server listens only on `127.0.0.1`
- **THEN** the request goes to `127.0.0.1`
- **Tests:** `tests/test_llm_transport_pinning.py::test_localhost_falls_back_to_the_next_checked_address`

#### Scenario: Priced host on a metadata address
- **WHEN** a priced endpoint resolves to `169.254.169.254` or `fd00:ec2::254`
- **THEN** the call fails when it connects, and no connection is made
- **Tests:** `tests/test_llm_transport_pinning.py::test_priced_endpoint_that_resolves_to_metadata_is_refused`

#### Scenario: Other cloud metadata forms
- **WHEN** an address is `100.100.100.200`, `192.0.0.192`, `fd20:ce::254`, or a NAT64 or 6to4 form of `169.254.169.254`
- **THEN** it is never local and a priced call to it is refused
- **Tests:** `tests/test_llm_transport_pinning.py::test_other_metadata_forms_are_never_local_or_allowed`

### Requirement: Host lookups are bounded and cached
The system SHALL wait at most `LOOKUP_TIMEOUT_SECONDS` for a host lookup and SHALL reuse an answer for `LOOKUP_CACHE_SECONDS`. A failed or timed-out lookup SHALL count as not local.

#### Scenario: Slow resolver
- **WHEN** the system resolver does not answer within the timeout
- **THEN** `resolves_to_local_only` returns `False` without waiting for the resolver
- **Tests:** `tests/test_llm_transport_pinning.py::test_slow_resolver_times_out_as_not_local`

#### Scenario: Repeated lookup
- **WHEN** the same host is checked twice within the cache time
- **THEN** the system resolver is asked once
- **Tests:** `tests/test_llm_transport_pinning.py::test_lookup_is_cached_per_host`

#### Scenario: A dead name does not block other hosts
- **WHEN** lookups for several names hang and more callers ask for one of them
- **THEN** that name is resolved once, its callers time out, and another host still resolves at once; a failed answer is reused for 5 s
- **Tests:** `tests/test_llm_transport_pinning.py::test_hung_hosts_do_not_starve_other_lookups`, `tests/test_llm_transport_pinning.py::test_failed_lookup_is_cached_briefly`

### Requirement: Private hosts run free only by an explicit choice
At `unit_cost_usd = 0`, the system SHALL run an `openai_compat` or `ollama` call only when every address is loopback, or every address is loopback, RFC 1918 or ULA and the admin set `free_local = true`. Otherwise it SHALL refuse with **Unknown cost**.

#### Scenario: LAN proxy without a price
- **WHEN** the `base_url` host resolves to `192.168.1.20`, `unit_cost_usd` is `0` and `free_local` is not set
- **THEN** the call and Connected Apps **Test** are refused with **Unknown cost**; with `free_local = true` or a price the call runs; a loopback host runs free without either
- **Tests:** `tests/test_llm_transport_pinning.py::test_private_endpoint_without_price_needs_an_explicit_free_choice`, `tests/e2e/test_j_pocket_onboarding.py::test_j_pocket_private_llm_host_needs_free_local`
