"""Safe outbound HTTP client with SSRF protection, size caps, and redirect controls.

Implements requirements from ADR-008, ADR-023, and F20:
- HTTPS enforcement in production
- Explicit IP blocklist (private RFC1918, loopback, link-local, CGNAT, metadata endpoints)
- DNS resolution validation (DNS rebinding prevention)
- Configurable timeout (default 10s)
- Response body size cap (default 1 MB / 1_048_576 bytes)
- Cross-host redirect refusal
"""

from __future__ import annotations

import http.client
import ipaddress
import json
import os
import re
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import Future
from dataclasses import dataclass
from typing import IO, Any

DEFAULT_TIMEOUT_SECONDS: float = 10.0
DEFAULT_MAX_BYTES: int = 1_048_576  # 1 MB
MAX_REDIRECTS: int = 3
LOOKUP_TIMEOUT_SECONDS: float = 2.0
LOOKUP_CACHE_SECONDS: float = 30.0
LOOKUP_FAILURE_CACHE_SECONDS: float = 5.0

CGNAT_NETWORK_V4 = ipaddress.ip_network("100.64.0.0/10")
LINK_LOCAL_NETWORK_V4 = ipaddress.ip_network("169.254.0.0/16")
BLOCKED_HOSTNAMES = frozenset(
    {
        "metadata.google.internal",
        "metadata",
        "instance-data",
    }
)


class SafeHTTPError(Exception):
    """Base exception for all safe_http errors."""


class UnsafeURLError(SafeHTTPError):
    """Raised when a URL is malformed, unresolvable, or violates security rules."""


class BlockedIPError(UnsafeURLError):
    """Raised when a URL targets a private, loopback, link-local, or metadata address."""


class InsecureSchemeError(UnsafeURLError):
    """Raised when a URL scheme is not allowed or violates production HTTPS policy."""


class ResponseTooLargeError(SafeHTTPError):
    """Raised when the response size exceeds the configured cap."""


class DeadlineExceeded(TimeoutError):
    """The caller's total time budget ran out (unlike a socket timeout on one request)."""


class CrossHostRedirectError(SafeHTTPError):
    """Raised when an HTTP redirect targets a different domain/host."""


@dataclass(frozen=True)
class SafeResponse:
    """Immutable representation of a safe HTTP response."""

    status_code: int
    headers: dict[str, str]
    content: bytes

    @property
    def text(self) -> str:
        """Decode response content as utf-8, replacing invalid sequences."""
        return self.content.decode("utf-8", errors="replace")

    def json(self) -> Any:
        """Parse response content as JSON."""
        return json.loads(self.text)


def is_ip_allowed(ip_str: str) -> bool:
    """Return True if the IP address is a safe, publicly-routable address."""
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return False

    if (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
    ):
        return False

    return not (
        isinstance(ip, ipaddress.IPv4Address)
        and (ip in CGNAT_NETWORK_V4 or ip in LINK_LOCAL_NETWORK_V4)
    )


def _allowed_test_hosts() -> frozenset[str]:
    app_env = os.environ.get("APP_ENV", "").strip().lower()
    env_name = os.environ.get("ENV", os.environ.get("ENVIRONMENT", "")).strip().lower()
    if app_env != "test" or env_name in ("staging", "production", "prod"):
        return frozenset()
    raw_hosts = os.environ.get("SAFE_HTTP_TEST_ALLOW_HOSTS", "")
    return frozenset(
        clean
        for item in raw_hosts.split(",")
        if (clean := item.strip().lower())
        and clean not in BLOCKED_HOSTNAMES
        and clean != "localhost"
    )


def _is_test_bridge_ip_allowed(hostname: str, ip_str: str) -> bool:
    if hostname not in _allowed_test_hosts():
        return False
    ip = ipaddress.ip_address(ip_str)
    if ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
        return False
    if isinstance(ip, ipaddress.IPv4Address) and ip in CGNAT_NETWORK_V4:
        return False
    return bool(ip.is_private)


def resolve_and_validate_host(hostname: str) -> list[str]:
    """Resolve hostname and assert that all resolved IP addresses are safe."""
    clean_host = hostname.strip().lower()
    if clean_host in BLOCKED_HOSTNAMES:
        raise BlockedIPError(f"Cloud metadata hostname blocked: {hostname}")

    # Check if host is already a literal IP
    try:
        ip = ipaddress.ip_address(clean_host)
        ip_str = str(ip)
        if not is_ip_allowed(ip_str):
            raise BlockedIPError(f"URL points to blocked IP: {ip_str}")
        return [ip_str]
    except ValueError:
        pass

    try:
        addr_info = socket.getaddrinfo(clean_host, None)
    except socket.gaierror as e:
        raise UnsafeURLError(f"Failed to resolve hostname {clean_host}: {e}") from e

    if not addr_info:
        raise UnsafeURLError(f"Hostname {clean_host} resolved to no addresses")

    resolved_ips: list[str] = []
    for item in addr_info:
        sockaddr = item[4]
        ip_str = str(sockaddr[0])
        if not (is_ip_allowed(ip_str) or _is_test_bridge_ip_allowed(clean_host, ip_str)):
            raise BlockedIPError(f"Hostname {clean_host} resolved to blocked IP: {ip_str}")
        resolved_ips.append(ip_str)

    return resolved_ips


_LOCAL_NETWORKS = tuple(
    ipaddress.ip_network(net)
    for net in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "fc00::/7")
)
_METADATA_IPS = frozenset(
    ipaddress.ip_address(ip)
    for ip in ("fd00:ec2::254", "fd20:ce::254", "100.100.100.200", "192.0.0.192")
)
_NAT64 = ipaddress.ip_network("64:ff9b::/96")


def _unwrap(ip_str: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address:
    """The IPv4 address inside an IPv4-mapped, NAT64 (`64:ff9b::/96`) or 6to4 address."""
    ip = ipaddress.ip_address(ip_str)
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            return ip.ipv4_mapped
        if ip.sixtofour is not None:
            return ip.sixtofour
        if ip in _NAT64:
            return ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
    return ip


def is_local_ip(ip_str: str) -> bool:
    """True for loopback, RFC 1918 or IPv6 ULA; never link-local, metadata or unspecified."""
    ip = _unwrap(ip_str)
    if ip.is_loopback:
        return True
    return ip not in _METADATA_IPS and any(ip in net for net in _LOCAL_NETWORKS)


def is_forbidden_llm_ip(ip_str: str) -> bool:
    """True for link-local, multicast, unspecified or cloud metadata addresses."""
    ip = _unwrap(ip_str)
    return ip.is_link_local or ip.is_multicast or ip.is_unspecified or ip in _METADATA_IPS


def is_loopback_ip(ip_str: str) -> bool:
    """True for `127.0.0.0/8`, `::1` and their IPv4-mapped, NAT64 and 6to4 forms."""
    return _unwrap(ip_str).is_loopback


# One daemon thread per host being resolved, shared by concurrent callers, so a hung name
# never blocks another host's lookup. ponytail: a hung name keeps its thread until the OS
# resolver gives up; callers for that name time out meanwhile.
_lookup_lock = threading.Lock()
_lookup_pending: dict[str, Future[tuple[str, ...]]] = {}
_lookup_cache: dict[str, tuple[float, tuple[str, ...]]] = {}


def _resolve_into(host: str, future: Future[tuple[str, ...]]) -> None:
    try:
        infos = socket.getaddrinfo(host, None)
        ips = tuple(dict.fromkeys(str(info[4][0]).split("%")[0] for info in infos))
    except (OSError, UnicodeError):
        ips = ()
    ttl = LOOKUP_CACHE_SECONDS if ips else LOOKUP_FAILURE_CACHE_SECONDS
    with _lookup_lock:
        _lookup_cache[host] = (time.monotonic() + ttl, ips)
        _lookup_pending.pop(host, None)
    future.set_result(ips)


def lookup_host(hostname: str) -> tuple[str, ...]:
    """Resolve a host with a bounded wait and a short per-host cache (issue #151).

    Returns the unique addresses (zone ids removed), or `()` when the lookup fails or
    takes longer than `LOOKUP_TIMEOUT_SECONDS`. Answers are kept `LOOKUP_CACHE_SECONDS`,
    failures `LOOKUP_FAILURE_CACHE_SECONDS`.
    """
    host = hostname.strip().lower()
    if not host:
        return ()
    with _lookup_lock:
        hit = _lookup_cache.get(host)
        if hit is not None and hit[0] > time.monotonic():
            return hit[1]
        future = _lookup_pending.get(host)
        if future is None:
            future = _lookup_pending[host] = Future()
            threading.Thread(
                target=_resolve_into, args=(host, future), name="macy-dns", daemon=True
            ).start()
    try:
        return future.result(timeout=LOOKUP_TIMEOUT_SECONDS)
    except TimeoutError:
        return ()


def resolves_to_local_only(hostname: str) -> bool:  # for M18-06 `require_local_llm_url`
    """True when every resolved address is loopback, RFC 1918 or IPv6 ULA (ADR-016, ADR-031).

    The name alone never decides: `host.docker.internal` passes because it resolves to a
    private address. Link-local and metadata (`169.254.169.254`, `fd00:ec2::254`),
    unspecified, multicast and CGNAT addresses are not local; a lookup failure or timeout
    is not local.
    """
    ips = lookup_host(hostname)
    return bool(ips) and all(is_local_ip(ip) for ip in ips)


def _is_production_environment(is_production: bool | None = None) -> bool:
    if is_production is not None:
        return is_production
    env_name = os.environ.get("APP_ENV", os.environ.get("ENV", "development")).lower()
    return env_name in ("production", "prod")


def _as_urlsplit_reads_it(url: str) -> str:
    """`urlsplit` drops tabs and line ends, so an "@" check must look at the same text."""
    return re.sub(r"[\t\r\n]", "", url)


# `urlsplit` accepts "h.example.com;key=x" as a host, so a path or key could hide in it.
_HOST_RE = re.compile(r"[\w.:\[\]-]+")
_REFUSED_IN_HEADER = re.compile(r"[\r\n\0]|[^\x00-\xff]")


def origin_only(url: str) -> str:
    """Keep only scheme://host[:port]; drop credentials, path and query (events, logs, errors)."""
    clean = _as_urlsplit_reads_it(url)
    try:
        parts = urllib.parse.urlsplit(clean)
        _ = parts.port  # raises on a port that is no number
    except ValueError:
        return "hidden address"
    if parts.scheme not in ("http", "https"):
        return "local file"
    if not parts.netloc or "@" in clean.partition(parts.netloc)[2]:
        # `user:pa/ss@host` parses as host `user`, so a later "@" can follow a credential.
        return "hidden address"
    host = parts.netloc.rpartition("@")[2]
    return f"{parts.scheme}://{host}" if _HOST_RE.fullmatch(host) else "hidden address"


def without_credentials(url: str, *, keep_query: bool = True, keep_fragment: bool = True) -> str:
    """Drop the user part of an address that people may see; hide one that can still hold it."""
    try:
        parts = urllib.parse.urlsplit(_as_urlsplit_reads_it(url))
        _ = parts.port  # raises on a port that is no number, such as `user:pa` of `user:pa/ss@host`
    except ValueError:
        return "hidden address"
    netloc = parts.netloc.rpartition("@")[2]
    needs_host = bool(netloc) or parts.scheme in ("http", "https")
    # `user:12345/ss@host` parses too, so an "@" is safe only where a path part starts (`/@writer`).
    after_host = f"{parts.path}?{parts.query}#{parts.fragment}"
    if (needs_host and not _HOST_RE.fullmatch(netloc)) or (
        parts.scheme != "file" and re.search(r"(?<!/)@", after_host)
    ):
        return "hidden address"
    query = parts.query if keep_query else ""
    fragment = parts.fragment if keep_fragment else ""
    return urllib.parse.urlunsplit((parts.scheme, netloc, parts.path, query, fragment))


def split_url(url: str) -> urllib.parse.SplitResult:
    """`urlsplit` with an error that does not repeat the URL: Python's own names the user part."""
    try:
        return urllib.parse.urlsplit(url)
    except ValueError:
        raise UnsafeURLError("URL has a malformed host") from None


def visible_setting(value: Any) -> Any:
    """The value with no user part in an address, also inside a list or a dictionary.

    Only an address with a user part, or one that does not parse, changes.
    """
    if isinstance(value, dict):
        return {name: visible_setting(item) for name, item in value.items()}
    if isinstance(value, list):
        return [visible_setting(item) for item in value]
    if not isinstance(value, str):
        return value
    try:
        parts = urllib.parse.urlsplit(value)
        _ = parts.port  # raises for `user:pa/ss@host`
    except ValueError:
        return without_credentials(value)
    # `user:12345/ss@host` and `user:/pass/@host` have a ":" behind the host name, so an "@" after
    # one can follow a password too. A setting needs no page such as `:8000/@writer`.
    has_colon = ":" in parts.netloc.rpartition("]")[2]
    if has_colon and "@" in parts.path + parts.query + parts.fragment:
        return "hidden address"
    return without_credentials(value) if "@" in parts.netloc else value


def validate_safe_url(url: str, is_production: bool | None = None) -> None:
    """Validate that the given URL is safe to fetch according to SSRF and scheme rules."""
    if not url or not isinstance(url, str):
        raise UnsafeURLError("URL must be a non-empty string")

    # No error here repeats the URL: it can hold a credential, and callers log or store the text.
    parsed = split_url(url.strip())
    scheme = parsed.scheme.lower()
    if scheme not in ("http", "https"):
        raise InsecureSchemeError("Unsupported scheme: use http or https")

    prod = _is_production_environment(is_production)
    if prod and scheme != "https":
        raise InsecureSchemeError("HTTPS is required in production")

    if not parsed.hostname:
        raise UnsafeURLError("URL missing valid hostname")
    if not _HOST_RE.fullmatch(parsed.netloc.rpartition("@")[2]):
        raise UnsafeURLError("URL has a malformed host")

    try:
        resolve_and_validate_host(parsed.hostname)
    except UnsafeURLError as exc:
        if "@" in _as_urlsplit_reads_it(url).partition(parsed.netloc)[2]:
            # `user:pa/ss@host`: the "host" is the user part, so keep it out of the error.
            raise type(exc)("URL has a malformed or blocked host") from None
        raise


class SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Redirect handler that blocks cross-host redirects and enforces SSRF rules on redirects."""

    def __init__(
        self,
        initial_host: str,
        is_production: bool = False,
        max_redirects: int = MAX_REDIRECTS,
    ) -> None:
        super().__init__()
        self.initial_host = initial_host.lower()
        self.is_production = is_production
        self.max_redirects = max_redirects
        self._redirect_count = 0

    def http_error_302(
        self, req: urllib.request.Request, fp: IO[bytes], code: int, msg: str, headers: Any
    ) -> Any:
        """urllib parses the new address before `redirect_request` sees it."""
        try:
            return super().http_error_302(req, fp, code, msg, headers)
        except ValueError:
            raise UnsafeURLError("URL has a malformed host") from None

    http_error_301 = http_error_303 = http_error_307 = http_error_308 = http_error_302

    def redirect_request(  # noqa: PLR0913
        self,
        req: urllib.request.Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> urllib.request.Request | None:
        self._redirect_count += 1
        if self._redirect_count > self.max_redirects:
            raise UnsafeURLError(f"Too many redirects: exceeded {self.max_redirects}")

        try:
            full_new_url = urllib.parse.urljoin(req.full_url, newurl)
        except ValueError:
            raise UnsafeURLError("URL has a malformed host") from None
        new_host = (split_url(full_new_url).hostname or "").lower()

        if new_host != self.initial_host:
            raise CrossHostRedirectError(
                f"Cross-host redirect refused: from {self.initial_host} to {new_host}"
            )

        validate_safe_url(full_new_url, is_production=self.is_production)
        new_req = super().redirect_request(req, fp, code, msg, headers, full_new_url)
        if new_req is not None and fp is not None:
            # urllib then calls fp.read() with no size; a closed response reads b"".
            fp.close()
        return new_req


def _check_content_length(response: Any, max_bytes: int) -> None:
    cl = response.headers.get("Content-Length")
    if cl is not None:
        try:
            if int(cl) > max_bytes:
                raise ResponseTooLargeError(
                    f"Response Content-Length {cl} exceeds {max_bytes} bytes cap"
                )
        except ValueError:
            pass


def _chunk_reader(response: Any) -> Any:
    """read1 returns after one socket read, so a slow-drip server meets the deadline check.

    An HTTPError wraps the real response in `fp`; anything else (tests, wrappers) uses read.
    """
    for candidate in (response, getattr(response, "fp", None)):
        if isinstance(candidate, http.client.HTTPResponse):
            return candidate.read1
    return response.read


def _read_body_with_cap(response: Any, max_bytes: int, deadline: float | None = None) -> bytes:
    """Read response body in chunks enforcing max_bytes and an optional monotonic deadline."""
    _check_content_length(response, max_bytes)
    chunks: list[bytes] = []
    total_read = 0
    chunk_size = 64 * 1024
    read = _chunk_reader(response)
    while True:
        if deadline is not None and time.monotonic() > deadline:
            raise DeadlineExceeded("Response passed its time limit")
        chunk = read(chunk_size)
        if not chunk:
            break
        if not isinstance(chunk, bytes):
            # A reader that is not a real socket must not dodge the byte cap.
            raise TypeError(f"Response body chunk is {type(chunk).__name__}, not bytes")
        total_read += len(chunk)
        if total_read > max_bytes:
            raise ResponseTooLargeError(
                f"Response body exceeds {max_bytes} bytes cap ({total_read} bytes read)"
            )
        chunks.append(chunk)

    return b"".join(chunks)


def _execute_request(
    req: urllib.request.Request,
    timeout: float,
    is_production: bool,
) -> Any:
    """Execute HTTP request with custom safe redirect handler."""
    host = urllib.parse.urlsplit(req.full_url).hostname or ""  # `req.host` keeps credentials
    handler = SafeRedirectHandler(initial_host=host, is_production=is_production)
    opener = urllib.request.build_opener(handler)
    return opener.open(req, timeout=timeout)


def safe_request(  # noqa: PLR0913
    method: str,
    url: str,
    *,
    is_production: bool | None = None,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    max_bytes: int = DEFAULT_MAX_BYTES,
    headers: dict[str, str] | None = None,
    data: bytes | None = None,
    json_data: Any = None,
    deadline: float | None = None,
) -> SafeResponse:
    """Perform a safe outbound HTTP request with SSRF guards and size limits."""
    prod = _is_production_environment(is_production)
    validate_safe_url(url, is_production=prod)
    if deadline is not None:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise DeadlineExceeded("Request passed its time limit")
        timeout = min(timeout, remaining)

    req_headers = dict(headers or {})
    if any(_REFUSED_IN_HEADER.search(value) for value in req_headers.values()):
        # `http.client` would repeat the value, which is often a key, in its error.
        raise UnsafeURLError(
            "A request header has a line break or a character that HTTP refuses. "
            "Check the stored key and enter it again"
        )
    req_body = data
    if json_data is not None:
        req_body = json.dumps(json_data).encode("utf-8")
        req_headers.setdefault("Content-Type", "application/json")

    req = urllib.request.Request(  # noqa: S310
        url,
        data=req_body,
        headers=req_headers,
        method=method.upper(),
    )

    try:
        response = _execute_request(req, timeout=timeout, is_production=prod)
    except http.client.InvalidURL:
        raise UnsafeURLError(
            "URL has a malformed host, port or path; a user name or password in it is not supported"
        ) from None
    except urllib.error.HTTPError as err:
        body = _read_body_with_cap(err, max_bytes=max_bytes, deadline=deadline)
        resp_headers = {k: v for k, v in err.headers.items()}
        return SafeResponse(
            status_code=err.code,
            headers=resp_headers,
            content=body,
        )

    try:
        body = _read_body_with_cap(response, max_bytes=max_bytes, deadline=deadline)
        status_code = getattr(response, "status", getattr(response, "code", 200))
        resp_headers = {k: v for k, v in response.headers.items()}
        return SafeResponse(
            status_code=status_code,
            headers=resp_headers,
            content=body,
        )
    finally:
        if hasattr(response, "close"):
            response.close()
