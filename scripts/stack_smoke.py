"""Deployed-shape smoke checks for the Team and Pocket stacks (H2-02, ADR-039, ADR-041).

Each probe calls one public route and checks that the service named in ADR-041 answered it.
"""

from __future__ import annotations

import argparse
import json
import ssl
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass

Response = tuple[int, dict[str, str], str]
Check = Callable[[Response], str | None]


@dataclass(frozen=True)
class Probe:
    name: str
    method: str
    path: str
    check: Check


def _json(resp: Response, status: int) -> dict[str, object] | str:
    code, headers, body = resp
    if code != status:
        return f"expected HTTP {status}, got {code}"
    if "json" not in headers.get("content-type", ""):
        return f"expected JSON, got {headers.get('content-type', 'no content-type')!r}"
    try:
        data = json.loads(body)
    except ValueError:
        return "invalid JSON body"
    return data if isinstance(data, dict) else "JSON body is not an object"


def _json_keys(status: int, *keys: str, https_key: str = "") -> Check:
    def check(resp: Response) -> str | None:
        data = _json(resp, status)
        if isinstance(data, str):
            return data
        missing = [k for k in keys if k not in data]
        if missing:
            return f"missing keys {missing}"
        value = data.get(https_key) if https_key else None
        first = value[0] if isinstance(value, list) and value else value
        if https_key and not str(first).startswith("https://"):
            return f"{https_key} is not HTTPS: {first!r}"
        return None

    return check


def _json_status(*statuses: int) -> Check:
    def check(resp: Response) -> str | None:
        reasons = [r for s in statuses if isinstance(r := _json(resp, s), str)]
        return None if len(reasons) < len(statuses) else reasons[0]

    return check


def _challenge(*, rfc9728: bool) -> Check:
    def check(resp: Response) -> str | None:
        code, headers, _ = resp
        header = headers.get("www-authenticate", "")
        if code != 401 or not header:
            return f"expected 401 with WWW-Authenticate, got {code} {header!r}"
        if rfc9728 and "resource_metadata" not in header:
            return "WWW-Authenticate has no RFC 9728 resource_metadata"
        return None

    return check


def _html(marker: str) -> Check:
    def check(resp: Response) -> str | None:
        code, headers, body = resp
        if code != 200 or "html" not in headers.get("content-type", ""):
            return f"expected 200 HTML, got {code} {headers.get('content-type', '')!r}"
        return None if marker in body else f"HTML has no {marker!r} (wrong upstream?)"

    return check


def _text(status: int, needle: str) -> Check:
    def check(resp: Response) -> str | None:
        code, _, body = resp
        return None if code == status and needle in body else f"expected {status} {needle!r}"

    return check


TEAM_PROBES = (
    Probe("mcp: protected-resource metadata", "GET", "/.well-known/oauth-protected-resource",
          _json_keys(200, "resource", "authorization_servers", https_key="authorization_servers")),
    Probe("mcp: 401 challenge", "POST", "/mcp", _challenge(rfc9728=True)),
    Probe("studio: authorization-server metadata", "GET", "/.well-known/oauth-authorization-server",
          _json_keys(200, "issuer", "registration_endpoint", https_key="issuer")),
    Probe("studio: oauth register", "POST", "/oauth/register", _json_status(400, 201)),
    Probe("studio: api", "GET", "/api/v1/auth/me", _json_status(401)),
    Probe("studio: spa", "GET", "/", _html("<title>Macy Studio</title>")),
)  # fmt: skip

POCKET_PROBES = (
    Probe("mcp: health", "GET", "/healthz", _text(200, "ok")),
    Probe("mcp: 401 challenge", "POST", "/mcp", _challenge(rfc9728=False)),
)

POCKET_STUDIO_PROBES = (
    Probe("studio: spa", "GET", "/", _html("<title>Macy Studio</title>")),
    Probe("studio: setup api", "GET", "/api/v1/auth/setup", _json_status(200)),
)
STACKS = {"team": TEAM_PROBES, "pocket": POCKET_PROBES, "pocket-studio": POCKET_STUDIO_PROBES}


def fetch(url: str, method: str, *, insecure: bool = False, timeout: float = 10.0) -> Response:
    """Return status, lower-case headers, and body; status 0 means no connection."""
    req = urllib.request.Request(  # noqa: S310 - URL comes from the operator's CLI flag
        url,
        method=method,
        data=b"{}" if method == "POST" else None,
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        },
    )
    ctx = ssl.create_default_context()
    if insecure:
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:  # noqa: S310
            return resp.status, {k.lower(): v for k, v in resp.headers.items()}, _read(resp)
    except urllib.error.HTTPError as err:
        return err.code, {k.lower(): v for k, v in err.headers.items()}, _read(err)
    except OSError as err:
        return 0, {}, str(err)


def _read(resp: object) -> str:
    raw = getattr(resp, "read")(65536)  # noqa: B009 - HTTPResponse and HTTPError share read()
    return raw.decode("utf-8", "replace") if isinstance(raw, bytes) else ""


def run_probes(probes: tuple[Probe, ...], base_url: str, *, insecure: bool = False) -> list[str]:
    """Return one failure line per probe that failed; empty means the stack matches ADR-041."""
    base = base_url.rstrip("/")
    failures = []
    for probe in probes:
        reason = probe.check(fetch(base + probe.path, probe.method, insecure=insecure))
        if reason:
            failures.append(f"{probe.name} ({probe.method} {probe.path}): {reason}")
    return failures


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stack", choices=tuple(STACKS))
    parser.add_argument(
        "--url", required=True, help="Team: Caddy. Pocket: MCP. Pocket-studio: Studio origin."
    )
    parser.add_argument("--insecure", action="store_true", help="Accept Caddy's local CA.")
    parser.add_argument("--attempts", type=int, default=1, help="Retry the suite while warming.")
    args = parser.parse_args(argv)
    probes = STACKS[args.stack]
    failures: list[str] = []
    for attempt in range(max(args.attempts, 1)):
        if attempt:
            time.sleep(5)
        failures = run_probes(probes, args.url, insecure=args.insecure)
        if not failures:
            break
    for line in failures or [f"{args.stack}: all {len(probes)} probes passed"]:
        print(line, file=sys.stderr if failures else sys.stdout)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
