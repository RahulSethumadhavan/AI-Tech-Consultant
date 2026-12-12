"""Async web & sitemap crawler with SSRF protection, robots.txt, retries, and SHA-256 dedup."""

import asyncio
import hashlib
import xml.etree.ElementTree as ET
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse, urlunparse
from urllib.robotparser import RobotFileParser

from html.parser import HTMLParser as StdlibHTMLParser
import httpx
from tenacity import AsyncRetrying, retry_if_exception, stop_after_attempt, wait_exponential

from app.core.errors import SSRFBlockedError
from app.core.logging import get_logger
from app.core.security import validate_external_url

logger = get_logger(__name__)

_RETRYABLE_STATUS_CODES: frozenset[int] = frozenset({429, 500, 502, 503, 504})
_REDIRECT_STATUS_CODES: frozenset[int] = frozenset({301, 302, 303, 307, 308})
_DEFAULT_USER_AGENT = "AITechConsultantBot/1.0"


class _RetryableHTTPStatusError(Exception):
    """Internal exception used by tenacity to retry transient HTTP status responses."""

    def __init__(self, status_code: int, url: str) -> None:
        super().__init__(f"HTTP {status_code} while fetching {url}")
        self.status_code = status_code
        self.url = url


def _is_retryable_crawl_exception(exc: BaseException) -> bool:
    return isinstance(
        exc,
        (
            httpx.TimeoutException,
            httpx.NetworkError,
            httpx.RemoteProtocolError,
            _RetryableHTTPStatusError,
        ),
    )


def validate_crawl_url(url: str, *, resolve_dns: bool = True) -> str:
    """Validate a crawl target URL against SSRF rules using core security checks."""
    return validate_external_url(url, resolve_dns=resolve_dns)


def normalize_url(url: str) -> str:
    """Normalize a URL by stripping fragments, tracking query params, and lowercasing scheme/host."""
    parsed = urlparse(url.strip())
    scheme = parsed.scheme.lower()
    netloc = parsed.netloc.lower()
    path = parsed.path or "/"
    if len(path) > 1 and path.endswith("/"):
        path = path.rstrip("/")
    query_items = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if not k.lower().startswith(("utm_", "fbclid", "gclid"))
    ]
    query = urlencode(query_items) if query_items else ""
    return urlunparse((scheme, netloc, path, parsed.params, query, ""))


def extract_article_id_from_url(url: str) -> Optional[str]:
    """Extract canonical article identifier from a support article URL (e.g., Freshdesk ID)."""
    path = urlparse(url).path
    parts = [p for p in path.split("/") if p]
    if "articles" in parts:
        idx = parts.index("articles")
        if idx + 1 < len(parts):
            slug = parts[idx + 1]
            prefix = slug.split("-", 1)[0]
            return prefix if prefix.isdigit() else slug
    return None


def is_support_article_url(url: str) -> bool:
    """Return True when URL points to an individual support documentation article."""
    lowered = urlparse(url).path.lower()
    return "/articles/" in lowered


def _origin_key(url: str) -> tuple[str, str]:
    parsed = urlparse(url)
    return parsed.scheme.lower(), parsed.netloc.lower()


class _StdlibLinkTitleParser(StdlibHTMLParser):
    """Lightweight stdlib HTML parser fallback when selectolax/bs4 are unavailable."""

    def __init__(self) -> None:
        super().__init__()
        self.in_title = False
        self.title_parts: list[str] = []
        self.hrefs: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        lower = tag.lower()
        if lower == "title":
            self.in_title = True
        elif lower == "a":
            for k, v in attrs:
                if k.lower() == "href" and v:
                    self.hrefs.append(v)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "title":
            self.in_title = False

    def handle_data(self, data: str) -> None:
        if self.in_title:
            self.title_parts.append(data)


def _extract_title_and_links(html: str, base_url: str) -> tuple[Optional[str], list[str]]:
    """Extract page title and normalized HTTP(S) hyperlinks from HTML."""
    title: Optional[str] = None
    raw_hrefs: list[str] = []

    try:
        from selectolax.parser import HTMLParser as SelectolaxParser

        tree = SelectolaxParser(html)
        title_node = tree.css_first("title")
        if title_node is not None:
            title = title_node.text(strip=True) or None
        for node in tree.css("a[href]"):
            href = node.attributes.get("href")
            if href:
                raw_hrefs.append(href)
    except Exception:
        try:
            from bs4 import BeautifulSoup

            soup = BeautifulSoup(html, "html.parser")
            if soup.title and soup.title.string:
                title = soup.title.string.strip() or None
            for tag in soup.find_all("a", href=True):
                raw_hrefs.append(str(tag["href"]))
        except Exception:
            fallback_parser = _StdlibLinkTitleParser()
            fallback_parser.feed(html)
            title_joined = "".join(fallback_parser.title_parts).strip()
            title = title_joined or None
            raw_hrefs = fallback_parser.hrefs

    discovered: list[str] = []
    for href in raw_hrefs:
        href_clean = href.strip()
        if not href_clean or href_clean.startswith(("#", "mailto:", "javascript:", "tel:")):
            continue
        joined = urljoin(base_url, href_clean)
        parsed = urlparse(joined)
        if parsed.scheme.lower() in {"http", "https"} and parsed.netloc:
            discovered.append(normalize_url(joined))

    return title, discovered


@dataclass
class SitemapEntry:
    """Single URL entry parsed from an XML sitemap with optional lastmod."""

    loc: str
    lastmod: Optional[str] = None


@dataclass
class SitemapDiscoveryResult:
    """Result of probing or parsing an XML sitemap / sitemapindex."""

    sitemap_url: str
    reachable: bool
    robots_allowed: bool
    xml_valid: bool
    entries: list[SitemapEntry] = field(default_factory=list)
    article_entries: list[SitemapEntry] = field(default_factory=list)
    nested_sitemaps: list[str] = field(default_factory=list)
    error: Optional[str] = None
    status_code: Optional[int] = None


def parse_sitemap_entries(xml_text: str) -> tuple[list[SitemapEntry], list[str], bool]:
    """Parse an XML sitemap or sitemap index into (entries, child_sitemap_urls, xml_valid)."""
    entries: list[SitemapEntry] = []
    sitemap_urls: list[str] = []

    if not xml_text or not xml_text.strip():
        return entries, sitemap_urls, False

    try:
        root = ET.fromstring(xml_text.strip())
    except ET.ParseError:
        return entries, sitemap_urls, False

    def _local_name(tag: str) -> str:
        return tag.rsplit("}", 1)[-1].lower()

    root_tag = _local_name(root.tag)
    if root_tag == "sitemapindex":
        for child in root:
            if _local_name(child.tag) == "sitemap":
                for sub in child:
                    if _local_name(sub.tag) == "loc" and sub.text:
                        sitemap_urls.append(sub.text.strip())
        return entries, sitemap_urls, True

    if root_tag == "urlset":
        for child in root:
            if _local_name(child.tag) == "url":
                loc_val: Optional[str] = None
                lastmod_val: Optional[str] = None
                for sub in child:
                    tag_name = _local_name(sub.tag)
                    if tag_name == "loc" and sub.text:
                        loc_val = sub.text.strip()
                    elif tag_name == "lastmod" and sub.text:
                        lastmod_val = sub.text.strip()
                if loc_val:
                    entries.append(SitemapEntry(loc=loc_val, lastmod=lastmod_val))
        return entries, sitemap_urls, True

    return entries, sitemap_urls, False


def parse_sitemap_xml(xml_text: str) -> tuple[list[str], list[str]]:
    """Parse an XML sitemap or sitemap index into (page_urls, child_sitemap_urls)."""
    entries, sitemap_urls, _ = parse_sitemap_entries(xml_text)
    return [entry.loc for entry in entries], sitemap_urls


def _extract_sitemaps_from_robots(robots_text: str, base_url: str) -> list[str]:
    """Extract Sitemap directives from robots.txt."""
    sitemaps: list[str] = []
    for line in robots_text.splitlines():
        stripped = line.strip()
        if stripped.lower().startswith("sitemap:"):
            target = stripped.split(":", 1)[1].strip()
            if target:
                sitemaps.append(urljoin(base_url, target))
    return sitemaps


@dataclass
class CrawledDocument:
    """Single successfully fetched and deduplicated web resource."""

    url: str
    final_url: str
    title: Optional[str]
    content_type: str
    raw_bytes: bytes
    text: str
    html: Optional[str]
    sha256: str
    depth: int
    status_code: int
    etag: Optional[str] = None
    last_modified: Optional[str] = None
    fetched_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass
class FailedCrawlItem:
    """Failed or blocked URL recorded during a crawl run."""

    url: str
    error: str
    status_code: Optional[int] = None
    attempts: int = 1


@dataclass
class CrawlResult:
    """Summary of a completed crawl run including documents, skips, and failures."""

    documents: list[CrawledDocument] = field(default_factory=list)
    skipped_urls: list[str] = field(default_factory=list)
    failed_urls: list[FailedCrawlItem] = field(default_factory=list)
    discovered_count: int = 0


class WebCrawler:
    """Bounded async crawler with SSRF guardrails, robots.txt, XML sitemaps, and dedup."""

    def __init__(
        self,
        *,
        concurrency: int = 4,
        max_depth: int = 2,
        max_pages: int = 25,
        timeout_seconds: float = 15.0,
        max_retries: int = 2,
        max_redirects: int = 5,
        user_agent: str = _DEFAULT_USER_AGENT,
        respect_robots: bool = True,
        resolve_dns: bool = True,
        same_origin_only: bool = True,
        client: Optional[httpx.AsyncClient] = None,
    ) -> None:
        self.concurrency = max(1, concurrency)
        self.max_depth = max(0, max_depth)
        self.max_pages = max(1, max_pages)
        self.timeout_seconds = timeout_seconds
        self.max_retries = max(0, max_retries)
        self.max_redirects = max(0, max_redirects)
        self.user_agent = user_agent
        self.respect_robots = respect_robots
        self.resolve_dns = resolve_dns
        self.same_origin_only = same_origin_only
        self._external_client = client
        self._robots_cache: dict[tuple[str, str], tuple[Optional[RobotFileParser], list[str]]] = {}

    async def _fetch_with_ssrf_redirects(
        self,
        client: httpx.AsyncClient,
        url: str,
        *,
        extra_headers: Optional[dict[str, str]] = None,
    ) -> tuple[httpx.Response, str, int]:
        """Fetch URL with tenacity retries and per-hop SSRF validation on redirects."""
        current_url = validate_crawl_url(url, resolve_dns=self.resolve_dns)
        headers = {"User-Agent": self.user_agent}
        if extra_headers:
            headers.update(extra_headers)

        attempts_used = 0

        async def _single_hop_request(target_url: str) -> httpx.Response:
            nonlocal attempts_used
            attempts = self.max_retries + 1
            async for attempt in AsyncRetrying(
                stop=stop_after_attempt(attempts),
                wait=wait_exponential(multiplier=0.2, min=0.2, max=2.0),
                retry=retry_if_exception(_is_retryable_crawl_exception),
                reraise=True,
            ):
                with attempt:
                    attempts_used += 1
                    resp = await client.get(
                        target_url,
                        headers=headers,
                        follow_redirects=False,
                        timeout=self.timeout_seconds,
                    )
                    if resp.status_code in _RETRYABLE_STATUS_CODES:
                        if resp.status_code == 429:
                            retry_after = resp.headers.get("retry-after")
                            if retry_after and retry_after.strip().isdigit():
                                await asyncio.sleep(min(float(retry_after.strip()), 5.0))
                        raise _RetryableHTTPStatusError(resp.status_code, target_url)
                    return resp
            raise AssertionError("Unreachable retry exit")  # pragma: no cover

        for _ in range(self.max_redirects + 1):
            resp = await _single_hop_request(current_url)
            if resp.status_code in _REDIRECT_STATUS_CODES:
                location = resp.headers.get("location")
                if not location:
                    return resp, current_url, attempts_used
                next_url = urljoin(current_url, location)
                current_url = validate_crawl_url(next_url, resolve_dns=self.resolve_dns)
                continue
            return resp, current_url, attempts_used

        raise httpx.TooManyRedirects(f"Exceeded {self.max_redirects} redirects for {url}")

    async def _get_robots_policy(
        self,
        client: httpx.AsyncClient,
        url: str,
    ) -> tuple[Optional[RobotFileParser], list[str]]:
        """Fetch and cache robots.txt policy and sitemap hints for an origin."""
        origin = _origin_key(url)
        if origin in self._robots_cache:
            return self._robots_cache[origin]

        robots_url = f"{origin[0]}://{origin[1]}/robots.txt"
        parser: Optional[RobotFileParser] = None
        sitemaps: list[str] = []

        try:
            resp, _, _ = await self._fetch_with_ssrf_redirects(client, robots_url)
            if resp.status_code == 200 and resp.text:
                parser = RobotFileParser()
                parser.set_url(robots_url)
                parser.parse(resp.text.splitlines())
                sitemaps = _extract_sitemaps_from_robots(resp.text, robots_url)
        except Exception as exc:
            logger.debug("Ignoring unavailable robots.txt for %s: %s", origin[1], exc)

        self._robots_cache[origin] = (parser, sitemaps)
        return parser, sitemaps

    async def _collect_sitemap_urls(
        self,
        client: httpx.AsyncClient,
        sitemap_urls: list[str],
        *,
        max_sitemaps: int = 5,
    ) -> list[str]:
        """Fetch and recursively parse XML sitemaps into candidate page URLs."""
        discovered: list[str] = []
        visited_sitemaps: set[str] = set()
        queue = deque(sitemap_urls)

        while queue and len(visited_sitemaps) < max_sitemaps:
            sm_url = normalize_url(queue.popleft())
            if sm_url in visited_sitemaps:
                continue
            visited_sitemaps.add(sm_url)

            try:
                resp, _, _ = await self._fetch_with_ssrf_redirects(client, sm_url)
            except Exception as exc:
                logger.debug("Skipping sitemap %s: %s", sm_url, exc)
                continue

            if resp.status_code != 200:
                continue

            page_urls, child_sitemaps = parse_sitemap_xml(resp.text)
            discovered.extend(page_urls)
            for child in child_sitemaps:
                if child not in visited_sitemaps:
                    queue.append(child)

        return discovered

    async def discover_sitemap_entries(
        self,
        sitemap_url: str,
        *,
        max_sitemaps: int = 25,
    ) -> SitemapDiscoveryResult:
        """Fetch and recursively parse a sitemap or sitemapindex, preserving lastmod and robots status."""
        validated_sm = validate_crawl_url(sitemap_url, resolve_dns=self.resolve_dns)
        seed_norm = normalize_url(validated_sm)
        owns_client = self._external_client is None
        client = self._external_client or httpx.AsyncClient(follow_redirects=False)

        try:
            robots_allowed = True
            if self.respect_robots:
                rp, _ = await self._get_robots_policy(client, seed_norm)
                if rp is not None and not rp.can_fetch(self.user_agent, seed_norm):
                    robots_allowed = False

            deduped: dict[str, SitemapEntry] = {}
            visited_sitemaps: set[str] = set()
            nested_sitemaps: list[str] = []
            queue: deque[str] = deque([seed_norm])
            xml_valid_any = False
            last_status: Optional[int] = None
            last_error: Optional[str] = None

            while queue and len(visited_sitemaps) < max_sitemaps:
                sm_url = normalize_url(queue.popleft())
                if sm_url in visited_sitemaps:
                    continue
                visited_sitemaps.add(sm_url)

                try:
                    resp, _, _ = await self._fetch_with_ssrf_redirects(client, sm_url)
                    last_status = resp.status_code
                except Exception as exc:
                    last_error = str(exc)
                    continue

                if resp.status_code >= 400:
                    last_error = f"HTTP {resp.status_code} fetching {sm_url}"
                    continue

                entries, child_sitemaps, xml_valid = parse_sitemap_entries(resp.text)
                if xml_valid:
                    xml_valid_any = True
                elif not last_error:
                    last_error = f"Invalid XML sitemap document at {sm_url}"

                for child in child_sitemaps:
                    child_norm = normalize_url(urljoin(sm_url, child))
                    if child_norm not in visited_sitemaps:
                        nested_sitemaps.append(child_norm)
                        queue.append(child_norm)

                for entry in entries:
                    abs_loc = normalize_url(urljoin(sm_url, entry.loc))
                    parsed_loc = urlparse(abs_loc)
                    if parsed_loc.scheme not in {"http", "https"} or not parsed_loc.netloc:
                        continue
                    if abs_loc not in deduped:
                        deduped[abs_loc] = SitemapEntry(loc=abs_loc, lastmod=entry.lastmod)

            all_entries = list(deduped.values())
            article_entries = [e for e in all_entries if is_support_article_url(e.loc)]
            return SitemapDiscoveryResult(
                sitemap_url=seed_norm,
                reachable=(last_status is not None and last_status < 400),
                robots_allowed=robots_allowed,
                xml_valid=xml_valid_any,
                entries=all_entries,
                article_entries=article_entries,
                nested_sitemaps=nested_sitemaps,
                error=last_error if not xml_valid_any else None,
                status_code=last_status,
            )
        finally:
            if owns_client:
                await client.aclose()

    async def fetch_article_batch(
        self,
        urls: list[str],
        *,
        known_etags: Optional[dict[str, str]] = None,
    ) -> tuple[list[CrawledDocument], list[str], list[FailedCrawlItem]]:
        """Fetch an explicit list of article URLs with semaphore concurrency, robots, and retries."""
        etag_map = dict(known_etags or {})
        semaphore = asyncio.Semaphore(self.concurrency)
        docs: list[CrawledDocument] = []
        skipped: list[str] = []
        failed: list[FailedCrawlItem] = []

        owns_client = self._external_client is None
        client = self._external_client or httpx.AsyncClient(follow_redirects=False)

        async def _fetch_one(raw_url: str) -> None:
            target_url = normalize_url(raw_url)
            async with semaphore:
                try:
                    validate_crawl_url(target_url, resolve_dns=self.resolve_dns)
                except SSRFBlockedError as exc:
                    failed.append(FailedCrawlItem(url=target_url, error=exc.message, attempts=1))
                    return

                if self.respect_robots:
                    rp, _ = await self._get_robots_policy(client, target_url)
                    if rp is not None and not rp.can_fetch(self.user_agent, target_url):
                        skipped.append(target_url)
                        return

                extra_headers: dict[str, str] = {}
                if target_url in etag_map:
                    extra_headers["If-None-Match"] = etag_map[target_url]

                attempts = 1
                try:
                    resp, final_url, attempts = await self._fetch_with_ssrf_redirects(
                        client,
                        target_url,
                        extra_headers=extra_headers or None,
                    )
                except SSRFBlockedError as exc:
                    failed.append(FailedCrawlItem(url=target_url, error=exc.message, attempts=attempts))
                    return
                except _RetryableHTTPStatusError as exc:
                    failed.append(
                        FailedCrawlItem(
                            url=target_url,
                            error=str(exc),
                            status_code=exc.status_code,
                            attempts=self.max_retries + 1,
                        )
                    )
                    return
                except Exception as exc:
                    failed.append(
                        FailedCrawlItem(
                            url=target_url,
                            error=str(exc),
                            attempts=self.max_retries + 1,
                        )
                    )
                    return

                if resp.status_code == 304:
                    skipped.append(target_url)
                    return
                if resp.status_code >= 400:
                    failed.append(
                        FailedCrawlItem(
                            url=target_url,
                            error=f"HTTP {resp.status_code}",
                            status_code=resp.status_code,
                            attempts=attempts,
                        )
                    )
                    return

                raw_bytes = resp.content or b""
                content_type = (
                    resp.headers.get("content-type", "text/html").split(";", 1)[0].strip().lower()
                )
                is_html = "html" in content_type or resp.text.lstrip().startswith("<")
                html_str = resp.text if is_html else None
                title = _extract_title_and_links(html_str, final_url)[0] if html_str else None
                docs.append(
                    CrawledDocument(
                        url=target_url,
                        final_url=final_url,
                        title=title,
                        content_type=content_type,
                        raw_bytes=raw_bytes,
                        text=resp.text if raw_bytes else "",
                        html=html_str,
                        sha256=hashlib.sha256(raw_bytes).hexdigest(),
                        depth=0,
                        status_code=resp.status_code,
                        etag=resp.headers.get("etag"),
                        last_modified=resp.headers.get("last-modified"),
                    )
                )

        try:
            await asyncio.gather(*[_fetch_one(u) for u in urls])
        finally:
            if owns_client:
                await client.aclose()

        return docs, skipped, failed

    async def crawl(
        self,
        seed_url: str,
        *,
        known_checksums: Optional[set[str]] = None,
        known_etags: Optional[dict[str, str]] = None,
        include_sitemap: bool = True,
    ) -> CrawlResult:
        """Crawl starting from a seed URL or XML sitemap with bounded concurrency and depth."""
        validated_seed = validate_crawl_url(seed_url, resolve_dns=self.resolve_dns)
        seed_norm = normalize_url(validated_seed)
        seed_origin = _origin_key(seed_norm)

        result = CrawlResult()
        seen_hashes: set[str] = set(known_checksums or set())
        etag_map: dict[str, str] = dict(known_etags or {})
        visited_urls: set[str] = set()
        queued_urls: set[str] = set()
        semaphore = asyncio.Semaphore(self.concurrency)

        owns_client = self._external_client is None
        client = self._external_client or httpx.AsyncClient(follow_redirects=False)

        try:
            queue: deque[tuple[str, int]] = deque()
            is_seed_sitemap = seed_norm.lower().endswith(".xml") or "sitemap" in urlparse(seed_norm).path.lower()

            if is_seed_sitemap:
                sitemap_pages = await self._collect_sitemap_urls(client, [seed_norm])
                if sitemap_pages:
                    for sm_page in sitemap_pages:
                        norm_page = normalize_url(sm_page)
                        if norm_page not in queued_urls:
                            queued_urls.add(norm_page)
                            queue.append((norm_page, 0))
                else:
                    queued_urls.add(seed_norm)
                    queue.append((seed_norm, 0))
            else:
                queued_urls.add(seed_norm)
                queue.append((seed_norm, 0))

            if self.respect_robots:
                _, robots_sitemaps = await self._get_robots_policy(client, seed_norm)
            else:
                robots_sitemaps = []

            if include_sitemap and not is_seed_sitemap:
                candidate_sitemaps = list(robots_sitemaps)
                default_sm = f"{seed_origin[0]}://{seed_origin[1]}/sitemap.xml"
                if default_sm not in candidate_sitemaps:
                    candidate_sitemaps.append(default_sm)
                sm_pages = await self._collect_sitemap_urls(client, candidate_sitemaps)
                for sm_page in sm_pages:
                    norm_page = normalize_url(sm_page)
                    if norm_page not in queued_urls:
                        queued_urls.add(norm_page)
                        queue.append((norm_page, 1 if self.max_depth >= 1 else 0))

            result.discovered_count = len(queued_urls)

            async def _process_one(target_url: str, depth: int) -> list[tuple[str, int]]:
                async with semaphore:
                    try:
                        validate_crawl_url(target_url, resolve_dns=self.resolve_dns)
                    except SSRFBlockedError as exc:
                        result.failed_urls.append(
                            FailedCrawlItem(url=target_url, error=exc.message, attempts=1)
                        )
                        return []

                    if self.respect_robots:
                        rp, _ = await self._get_robots_policy(client, target_url)
                        if rp is not None and not rp.can_fetch(self.user_agent, target_url):
                            result.skipped_urls.append(target_url)
                            return []

                    extra_headers: dict[str, str] = {}
                    if target_url in etag_map:
                        extra_headers["If-None-Match"] = etag_map[target_url]

                    attempts = 1
                    try:
                        resp, final_url, attempts = await self._fetch_with_ssrf_redirects(
                            client,
                            target_url,
                            extra_headers=extra_headers or None,
                        )
                    except SSRFBlockedError as exc:
                        result.failed_urls.append(
                            FailedCrawlItem(url=target_url, error=exc.message, attempts=attempts)
                        )
                        return []
                    except _RetryableHTTPStatusError as exc:
                        result.failed_urls.append(
                            FailedCrawlItem(
                                url=target_url,
                                error=str(exc),
                                status_code=exc.status_code,
                                attempts=self.max_retries + 1,
                            )
                        )
                        return []
                    except Exception as exc:
                        result.failed_urls.append(
                            FailedCrawlItem(
                                url=target_url,
                                error=str(exc),
                                attempts=self.max_retries + 1,
                            )
                        )
                        return []

                    if resp.status_code == 304:
                        result.skipped_urls.append(target_url)
                        return []

                    if resp.status_code >= 400:
                        result.failed_urls.append(
                            FailedCrawlItem(
                                url=target_url,
                                error=f"HTTP {resp.status_code}",
                                status_code=resp.status_code,
                                attempts=attempts,
                            )
                        )
                        return []

                    raw_bytes = resp.content or b""
                    content_type = (
                        resp.headers.get("content-type", "text/html")
                        .split(";", 1)[0]
                        .strip()
                        .lower()
                    )

                    # Handle XML sitemap if seed URL was not recognized by extension alone
                    if content_type in {"application/xml", "text/xml"} and (
                        "<urlset" in resp.text or "<sitemapindex" in resp.text
                    ):
                        sm_pages, child_sitemaps = parse_sitemap_xml(resp.text)
                        next_items: list[tuple[str, int]] = []
                        if child_sitemaps:
                            nested = await self._collect_sitemap_urls(client, child_sitemaps)
                            sm_pages.extend(nested)
                        for p in sm_pages:
                            next_items.append((normalize_url(p), depth))
                        return next_items

                    checksum = hashlib.sha256(raw_bytes).hexdigest()
                    if checksum in seen_hashes:
                        result.skipped_urls.append(target_url)
                        return []
                    seen_hashes.add(checksum)

                    is_html = "html" in content_type or resp.text.lstrip().startswith("<")
                    html_str = resp.text if is_html else None
                    title: Optional[str] = None
                    discovered_links: list[tuple[str, int]] = []

                    if html_str is not None:
                        title, links = _extract_title_and_links(html_str, final_url)
                        if depth < self.max_depth:
                            for link in links:
                                if self.same_origin_only and _origin_key(link) != seed_origin:
                                    continue
                                discovered_links.append((link, depth + 1))

                    doc = CrawledDocument(
                        url=target_url,
                        final_url=final_url,
                        title=title,
                        content_type=content_type,
                        raw_bytes=raw_bytes,
                        text=resp.text if raw_bytes else "",
                        html=html_str,
                        sha256=checksum,
                        depth=depth,
                        status_code=resp.status_code,
                        etag=resp.headers.get("etag"),
                        last_modified=resp.headers.get("last-modified"),
                    )
                    result.documents.append(doc)
                    return discovered_links

            while queue and len(visited_urls) < self.max_pages:
                batch: list[tuple[str, int]] = []
                while queue and len(batch) < self.concurrency and (len(visited_urls) + len(batch)) < self.max_pages:
                    next_url, depth = queue.popleft()
                    if next_url in visited_urls:
                        continue
                    visited_urls.add(next_url)
                    batch.append((next_url, depth))

                if not batch:
                    break

                child_lists = await asyncio.gather(*[_process_one(u, d) for u, d in batch])
                for children in child_lists:
                    for child_url, child_depth in children:
                        if child_url not in visited_urls and child_url not in queued_urls:
                            if self.same_origin_only and _origin_key(child_url) != seed_origin:
                                continue
                            queued_urls.add(child_url)
                            queue.append((child_url, child_depth))
                            result.discovered_count += 1
        finally:
            if owns_client:
                await client.aclose()

        return result
