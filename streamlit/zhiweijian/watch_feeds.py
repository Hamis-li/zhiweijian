"""Read fixed government and local news indexes. Never fetch a URL supplied by the reader."""
import http.client
import ssl
import zlib
import re
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from threading import Lock
from urllib.parse import urljoin, urlsplit

from watch_sources import FEEDS
from public_http import CLIENT, INDEX_LIMIT, decode_public, system_text

BEIJING = timezone(timedelta(hours=8))
TTL = 600
DATE = re.compile(r"(?:20\d{2}-)?\d{2}-\d{2}(?:\s+\d\d:\d\d)?$")
ARTICLE = re.compile(r"/(?:gk|xw)/[\w/-]+/t(\d{8})_\d+\.shtml$", re.ASCII)


@dataclass(frozen=True)
class Article:
    title: str
    url: str
    published: str


@dataclass(frozen=True)
class Snapshot:
    rows: tuple = ()
    fetched: str = ""
    failed: bool = False


class IndexParser(HTMLParser):
    def __init__(self, key):
        super().__init__()
        self.key = key
        self.base = FEEDS[key][1]
        self.rows = {}
        self.anchor = None

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.anchor = (dict(attrs), [])

    def handle_data(self, data):
        if self.anchor:
            self.anchor[1].append(data)

    def handle_endtag(self, tag):
        if tag != "a" or self.anchor is None:
            return
        attrs, chunks = self.anchor
        self.anchor = None
        href = (attrs.get("href") or "").strip()
        if not href or "\\" in href or any(ord(c) < 32 for c in href):
            return
        try:
            parts = urlsplit(urljoin(self.base, href))
        except ValueError:
            return
        if (parts.scheme != "https" or parts.netloc != urlsplit(self.base).netloc
                or parts.query or parts.fragment):
            return
        url = parts.geturl()
        title = " ".join(" ".join(chunks).split())
        found = DATE.search(title)
        published = found.group() if found else ""
        if found:
            title = title[:found.start()].strip()
        title = " ".join((attrs.get("title") or title).split())
        if len(title) < 5 or len(title) > 240 or url in self.rows:
            return
        if self.key == "gs":
            if not re.fullmatch(r"/info/[0-9]+/[0-9]+\.htm", parts.path):
                return
            # Some teasers lead with day and year-month. Do not guess the year.
            stamp = re.match(r"(\d{2})\s+(20\d\d-\d\d)\s+", title)
            if stamp:
                published = stamp[2] + "-" + stamp[1]
                title = title[stamp.end():]
            elif not published:
                return
        elif self.key == "news":
            # The regional homepage often omits dates in the link text. Only the
            # day encoded in its canonical article path is available at this stage.
            article = re.fullmatch(r"/news/(20[0-9]{2})/([0-9]{2}-[0-9]{2})/[0-9]+\.shtml", parts.path)
            if not article:
                return
            published = article[1] + "-" + article[2]
        else:
            path = ARTICLE.fullmatch(parts.path)
            if not path or not parts.path.startswith("/gk/" if self.key == "reports" else "/xw/"):
                return
            if self.key == "reports" and "报告" not in title:
                return
            if not published:
                try:
                    published = datetime.strptime(path[1], "%Y%m%d").date().isoformat()
                except ValueError:
                    return
        try:
            datetime.fromisoformat(("2000-" if len(published) == 5 else "") + published)
        except ValueError:
            return
        self.rows[url] = Article(title, url, published)


def parse_index(key, text):
    parser = IndexParser(key)
    parser.feed(text)
    parser.close()
    if not parser.rows:
        raise ValueError("栏目没有可识别的文章")
    rows = parser.rows.values()
    if key == "news":
        rows = sorted(rows, key=lambda row: row.published, reverse=True)
    return tuple(rows)[:100]


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def download_index(key):
    request = urllib.request.Request(FEEDS[key][1], headers={
        "User-Agent": CLIENT,
        "Accept-Encoding": "gzip",
    })
    try:
        with urllib.request.build_opener(_NoRedirects).open(request, timeout=5) as response:
            raw = response.read(INDEX_LIMIT + 1)
    except urllib.error.HTTPError:
        # Respect access errors, redirects and rate limits.
        raise
    except (urllib.error.URLError, ConnectionError, http.client.HTTPException) as exc:
        if isinstance(getattr(exc, "reason", exc), ssl.SSLCertVerificationError):
            raise
        return system_text(key)
    return decode_public(raw, INDEX_LIMIT, key=key)


class Channel:
    """A small shared cache for public rows only, isolated by publisher."""
    def __init__(self, key):
        self.key = key
        self.lock = Lock()
        self.snapshot = Snapshot()
        self.checked = float("-inf")

    def read(self, refresh=False):
        with self.lock:
            delay = 30 if refresh or self.snapshot.failed else TTL
            if time.monotonic() - self.checked < delay:
                return self.snapshot
            try:
                rows = parse_index(self.key, download_index(self.key))
            except (OSError, ValueError, EOFError, zlib.error, http.client.HTTPException):
                self.snapshot = Snapshot(self.snapshot.rows, self.snapshot.fetched, failed=True)
            else:
                self.snapshot = Snapshot(rows, datetime.now(BEIJING).strftime("%Y-%m-%d %H:%M"))
            self.checked = time.monotonic()
            return self.snapshot


CHANNELS = {key: Channel(key) for key in FEEDS}


def read_channels(keys, refresh=False):
    sources = [CHANNELS[k] for k in keys if k in CHANNELS]
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = pool.map(lambda channel: channel.read(refresh), sources)
        return {channel.key: result for channel, result in zip(sources, results)}


def matches_quake(item):
    """Headline candidates only. Never infer a location from the publisher."""
    if len(item.published) >= 10 and item.published[:10] < "2026-12-14":
        return False
    return ("地震" in item.title or "抗震" in item.title) and (
        "会宁" in item.title or "西吉" in item.title
        or ("甘肃" in item.title and "宁夏" in item.title)
    )


def matching_reports(rows, terms, context=None):
    normalized = lambda s: re.sub(r"[·•“”\s./－-]", "", s).casefold()
    tokens = [normalized(t) for t in terms.split()]
    context = context or {}
    seen = set()
    for date, title, url in rows:
        haystack = normalized(date + title + context.get(url, ""))
        if url in seen or not all(t in haystack for t in tokens):
            continue
        seen.add(url)
        yield date, title, url
