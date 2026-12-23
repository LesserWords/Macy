"""Sitemap parsing, SSRF-guarded fetching, and title extraction (F08 AC3)."""

from __future__ import annotations

import html
import logging
import os
import re
import time
import urllib.parse
import xml.etree.ElementTree as std_ET
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import defusedxml.ElementTree as ET

from engine import config, safe_http

logger = logging.getLogger(__name__)

# One import stays bounded however big or hostile the sitemap is (M18-06 S13 review).
MAX_CHILD_SITEMAPS = 50
MAX_URLS = 5_000
MAX_TITLE_FETCHES = 200
DEADLINE_SECONDS = 120.0


def slug_to_title(url: str) -> str:
    """Generate human-readable title from the URL slug as fallback."""
    parsed = urllib.parse.urlparse(url)
    path = parsed.path.rstrip("/")
    if not path:
        return parsed.netloc or "Article"
    slug = path.split("/")[-1]
    # Remove file extension if present (e.g., .html)
    slug = re.sub(r"\.[a-zA-Z0-9]+$", "", slug)
    words = [w for w in re.split(r"[-_]+", slug) if w]
    if not words:
        return "Article"
    # Capitalize words preserving numbers and common capitalization
    return " ".join(words).strip().capitalize()


def clean_page_title(raw_title: str) -> str:
    """Unescape HTML entities and strip site-branding suffixes from page titles."""
    unescaped = html.unescape(raw_title).strip()
    # Strip site name suffixes: 'Title &ndash; Site Name', 'Title | Site', 'Title - Site'
    cleaned = re.split(r"\s+[–\-|—]\s+", unescaped)[0].strip()
    return cleaned if cleaned else unescaped


TITLE_SCAN_CHARS = 65_536


def extract_title_from_html(html_content: str) -> str | None:
    """Extract article title from OpenGraph metadata or <title> tag in HTML.

    Scans only the first `TITLE_SCAN_CHARS` with bounded classes, so a hostile page
    cannot make the regexes run for minutes.
    """
    html_content = html_content[:TITLE_SCAN_CHARS]
    # 1. Check og:title
    og_match = re.search(
        r'<meta\s[^>]{0,1024}?property=["\']og:title["\']\s+content=["\']([^"\']{0,1024})["\']',
        html_content,
        re.IGNORECASE,
    )
    if not og_match:
        og_match = re.search(
            r'<meta\s[^>]{0,1024}?content=["\']([^"\']{0,1024})["\']\s+property=["\']og:title["\']',
            html_content,
            re.IGNORECASE,
        )
    if og_match and og_match.group(1).strip():
        return clean_page_title(og_match.group(1))

    # 2. Check <title> tag
    title_match = re.search(
        r"<title[^>]{0,256}>([^<]{0,1024})</title>", html_content, re.IGNORECASE | re.DOTALL
    )
    if title_match and title_match.group(1).strip():
        return clean_page_title(title_match.group(1))

    # 3. Check <h1> tag
    h1_match = re.search(
        r"<h1[^>]{0,256}>(.{0,2048}?)</h1>", html_content, re.IGNORECASE | re.DOTALL
    )
    if h1_match and h1_match.group(1).strip():
        # Remove inner tags from h1 if any
        h1_text = re.sub(r"<[^>]+>", "", h1_match.group(1)).strip()
        if h1_text:
            return clean_page_title(h1_text)

    return None


def parse_iso_datetime(date_str: str | None) -> datetime | None:
    """Parse ISO 8601 date or datetime string into UTC datetime."""
    if not date_str:
        return None
    val = date_str.strip()
    try:
        dt = datetime.fromisoformat(val)
        return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)
    except (ValueError, TypeError):
        return None


def _load_content(
    url_or_path: str,
    *,
    timeout: float = 10.0,
    is_production: bool | None = None,
    deadline: float | None = None,
) -> bytes:
    """Load content safely from HTTP/HTTPS URL, or a local fixture file outside production."""
    local_ok = not safe_http._is_production_environment(is_production)
    if local_ok and url_or_path.startswith("file://"):
        local_path = url_or_path[7:]
        return Path(local_path).read_bytes()
    if local_ok and os.path.exists(url_or_path):
        return Path(url_or_path).read_bytes()

    safe_http.validate_safe_url(url_or_path, is_production=is_production)
    resp = safe_http.safe_request(
        "GET",
        url_or_path,
        headers={"User-Agent": config.get_user_agent()},
        timeout=timeout,
        is_production=is_production,
        deadline=deadline,
    )
    if resp.status_code >= 400:
        msg = (
            f"Failed to fetch sitemap {safe_http.origin_only(url_or_path)}: HTTP {resp.status_code}"
        )
        raise RuntimeError(msg)
    return resp.content


def _extract_child_text(parent: std_ET.Element, suffix: str) -> str | None:
    for child in parent:
        if child.tag.endswith(suffix) and child.text:
            text = child.text.strip()
            if text:
                return str(text)
    return None


def _parse_urlset(root: std_ET.Element) -> list[dict[str, Any]]:
    """Parse <urlset> entries into raw dicts."""
    results: list[dict[str, Any]] = []
    for el in root.iter():
        if el.tag.endswith("url"):
            loc = _extract_child_text(el, "loc")
            if loc:
                results.append({"loc": loc, "lastmod": _extract_child_text(el, "lastmod")})
    return results


def _parse_sitemapindex(root: std_ET.Element) -> list[str]:
    """Parse <sitemapindex> child sitemap URLs."""
    sub_urls: list[str] = []
    for el in root.iter():
        if el.tag.endswith("sitemap"):
            loc = _extract_child_text(el, "loc")
            if loc:
                sub_urls.append(loc)
    return sub_urls


def _expand_sitemapindex(
    sub_sitemaps: list[str],
    *,
    timeout: float,
    is_production: bool | None,
    max_depth: int,
    budget: dict[str, Any],
) -> list[dict[str, Any]]:
    aggregated: list[dict[str, Any]] = []
    read = 0
    for sub_url in sub_sitemaps:
        # sitemaps.org: children live on the sitemap's host; one child budget per import.
        # A local fixture file (development only) has no host.
        host = budget["host"]
        if host is not None and urllib.parse.urlsplit(sub_url).hostname != host:
            continue
        if budget["children_left"] <= 0:
            break
        budget["children_left"] -= 1
        try:
            aggregated.extend(
                _collect_entries(
                    sub_url,
                    timeout=timeout,
                    is_production=is_production,
                    max_depth=max_depth - 1,
                    budget=budget,
                )
            )
            read += 1
        except safe_http.DeadlineExceeded:
            raise  # the import's total budget; a socket timeout only skips this child
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "Failed to expand sub-sitemap %s: %s", safe_http.origin_only(sub_url), exc
            )
        if len(aggregated) > MAX_URLS:
            break
    if sub_sitemaps and read == 0:
        msg = "None of the child sitemaps could be read"
        raise RuntimeError(msg)
    return aggregated


def _resolve_article_title(
    loc: str,
    *,
    timeout: float,
    is_production: bool | None,
    fetch_titles: bool,
    deadline: float | None = None,
) -> str:
    fallback = slug_to_title(loc)
    if not fetch_titles or not loc.startswith(("http://", "https://")):
        return fallback
    try:
        resp = safe_http.safe_request(
            "GET",
            loc,
            headers={"User-Agent": config.get_user_agent()},
            timeout=min(timeout, 5.0),
            is_production=is_production,
            deadline=deadline,
        )
        if 200 <= resp.status_code < 300:
            extracted = extract_title_from_html(resp.text)
            if extracted:
                return extracted
    except Exception as exc:  # noqa: BLE001
        logger.debug(
            "Could not fetch page title for %s, falling back to slug: %s",
            safe_http.origin_only(loc),
            exc,
        )
    return fallback


def _collect_entries(
    url_or_path: str,
    *,
    timeout: float,
    is_production: bool | None,
    max_depth: int,
    budget: dict[str, Any],
) -> list[dict[str, Any]]:
    """Raw `{loc, lastmod}` entries of a sitemap, expanding index files.

    `budget` is shared by the whole import: `host`, `children_left` and `deadline`.
    """
    deadline = budget["deadline"]
    if time.monotonic() > deadline:
        msg = "Sitemap import passed its time limit"
        raise safe_http.DeadlineExceeded(msg)
    raw_content = _load_content(
        url_or_path, timeout=timeout, is_production=is_production, deadline=deadline
    )
    try:
        root = ET.fromstring(raw_content)
    except ET.ParseError as err:
        msg = f"Invalid sitemap XML at {safe_http.origin_only(url_or_path)}: {err}"
        raise ValueError(msg) from err
    if root.tag.lower().endswith("sitemapindex") and max_depth > 0:
        return _expand_sitemapindex(
            _parse_sitemapindex(root),
            timeout=timeout,
            is_production=is_production,
            max_depth=max_depth,
            budget=budget,
        )
    return _parse_urlset(root)


def fetch_sitemap_articles(  # noqa: PLR0913
    sitemap_url_or_path: str,
    *,
    timeout: float = 10.0,
    is_production: bool | None = None,
    fetch_titles: bool = False,
    max_depth: int = 2,
) -> list[dict[str, Any]]:
    """Fetch, parse sitemap (expanding index files), and extract article metadata (F08 AC3).

    Bounded: `MAX_CHILD_SITEMAPS`, `MAX_URLS`, `DEADLINE_SECONDS`, and at most
    `MAX_TITLE_FETCHES` page titles, read only from the sitemap's own host.

    Returns list of article dicts:
        url: article URL
        title: article title (extracted from HTML if fetch_titles=True, else slug)
        published_at: UTC datetime if lastmod present, else None
        raw: metadata dict
    """
    deadline = time.monotonic() + DEADLINE_SECONDS
    parts = urllib.parse.urlsplit(sitemap_url_or_path)
    host = parts.hostname if parts.scheme in ("http", "https") else None
    entries = _collect_entries(
        sitemap_url_or_path,
        timeout=timeout,
        is_production=is_production,
        max_depth=max_depth,
        budget={"host": host, "children_left": MAX_CHILD_SITEMAPS, "deadline": deadline},
    )
    if len(entries) > MAX_URLS:
        msg = f"The sitemap lists more than {MAX_URLS} posts; import its child sitemaps one by one"
        raise ValueError(msg)
    titles_left = MAX_TITLE_FETCHES if fetch_titles else 0
    articles: list[dict[str, Any]] = []
    for entry in entries:
        loc = entry["loc"]
        fetch = (
            titles_left > 0
            and host is not None
            and urllib.parse.urlsplit(loc).hostname == host
            and time.monotonic() < deadline
        )
        titles_left -= int(fetch)
        articles.append(
            {
                "url": loc,
                "title": _resolve_article_title(
                    loc,
                    timeout=timeout,
                    is_production=is_production,
                    fetch_titles=fetch,
                    deadline=deadline,
                ),
                "published_at": parse_iso_datetime(entry["lastmod"]),
                "raw": {"lastmod": entry["lastmod"]},
            }
        )
    return articles
