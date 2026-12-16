"""Name-based lookups on fixed public news desks. No reader-supplied URLs are fetched."""
import gzip
import http.client
import json
import re
import shutil
import sys
import ssl
import subprocess
import unicodedata
import urllib.error
import urllib.request
import zlib
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from html import unescape
from html.parser import HTMLParser
from threading import BoundedSemaphore
from urllib.parse import urlencode, urlsplit

from public_http import CLIENT, INDEX_LIMIT, decode_public
from watch_feeds import BEIJING, CHANNELS, _NoRedirects

DESKS = {
    "web": ("央视网 · 新闻", "https://search.cctv.com/search.php"),
    "video": ("央视网 · 视频", "https://search.cctv.com/ifsearch.php"),
    "news": ("中国新闻网 · 报道", "https://sou.chinanews.com.cn/search.do"),
    "recent": ("中国新闻网 · 最新进展", "https://sou.chinanews.com.cn/search.do"),
    "photo": ("中国新闻网 · 图片", "https://sou.chinanews.com.cn/search.do"),
}
GATE = BoundedSemaphore(12)
PUBLIC_NAME = re.compile(r"""[\u3400-\u9fffA-Za-z0-9 ·•“”‘’"'./()—_、,°-]{2,90}""")
PRIVATE = re.compile(r"(?i)(?:https?|www)[.:/]|[a-z0-9]\.[a-z]|\d{9,}|(密码|密钥|身份证|手机号|家庭住址)")
CCTV_PATH = re.compile(r"/\d{4}/\d{2}/\d{2}/(?:ARTI|VIDE|PHOA|PHOT|PAGE)[a-zA-Z0-9_]+\.shtml")
CHINA_PATH = re.compile(r"/(?:[\w-]+/){1,9}[\w-]+\.(?:shtml|html|htm)", re.ASCII)
REPORT_DESK = "应急管理部 · 调查目录"


def public_name(value):
    if not isinstance(value, str):
        return ""
    text = " ".join(unicodedata.normalize("NFKC", value).split())
    if (not PUBLIC_NAME.fullmatch(text) or PRIVATE.search(re.sub(r"[ ()-]", "", text))
            or not re.search(r"[\u3400-\u9fffA-Za-z]", text)):
        return ""
    return text


def search_url(desk, terms):
    query = public_name(terms)
    if not query:
        raise ValueError("请只输入公开事件名称")
    base = DESKS[desk][1]
    if desk in ("web", "video"):
        params = dict(qtext=query, sort="relevance", type="web", page=1)
    else:
        params = dict(q=query, sortType="time" if desk == "recent" else "_score",
                      channel="tp" if desk == "photo" else "all")
    return base + "?" + urlencode(params)


def _url(value, source):
    if not isinstance(value, str) or len(value) > 320 or re.search(r"[\s\\?#]", value):
        return ""
    try:
        u = urlsplit(value)
    except ValueError:
        return ""
    if u.scheme not in ("http", "https"):
        return ""
    if source == "china":
        if u.netloc not in ("www.chinanews.com.cn", "www.chinanews.com", "chinanews.com.cn"):
            return ""
        if CHINA_PATH.fullmatch(u.path):
            return "https://www.chinanews.com.cn" + u.path
    elif u.netloc in ("news.cctv.com", "tv.cctv.com", "photo.cctv.com", "v.cctv.com"):
        if CCTV_PATH.fullmatch(u.path):
            return "https://" + u.netloc + u.path
    return ""


def _date(value):
    if not isinstance(value, str):
        return ""
    stamp = re.search(r"(?<!\d)20\d\d-\d\d-\d\d(?: \d\d:\d\d)?", value)
    if not stamp:
        return ""
    try:
        datetime.fromisoformat(stamp[0])
        return stamp[0]
    except ValueError:
        return ""


def _plain(value):
    if not isinstance(value, str):
        return ""
    return " ".join(unescape(re.sub(r"<[^>]{0,300}>", "", value[:2200])).split())


def _item(url, title, date, publisher, kind, excerpt="", basis="发布时间"):
    title, date = _plain(title), _date(date)
    if not url or not date or len(title) < 4 or len(title) > 240:
        return None
    text = _plain(excerpt)
    if text and (text == title or len(text) < 12):
        text = ""
    if len(text) > 78:
        text = text[:77].rstrip("，。… ") + "…"
    return dict(url=url, title=title, date=date, publisher=publisher,
                kind=kind, note=text, basis=basis, origin="检索结果")


def _unique(rows, empty=False):
    seen, result = set(), []
    for row in rows:
        if row and row["url"] not in seen:
            seen.add(row["url"])
            result.append(row)
    if not result and not empty:
        raise ValueError("栏目格式变化或无有效详情链接")
    return result[:20]


def parse_china(text):
    marker = re.search(r"\bvar\s+docArr\s*=\s*", text)
    if not marker:
        raise ValueError("未找到报道列表")
    data, _ = json.JSONDecoder().raw_decode(text, marker.end())
    if not isinstance(data, list):
        raise ValueError("报道列表无效")
    rows = []
    for raw in data[:30]:
        if not isinstance(raw, dict):
            continue
        title = raw.get("title")
        if isinstance(title, list):
            title = " ".join(t for t in title if isinstance(t, str))
        url = _url(raw.get("url"), "china")
        channel = raw.get("primary_channel")
        kind = "图集" if channel == "tp" or "/tp/" in url else (
            "视频" if channel == "sp" or "/shipin/" in url else "报道")
        date = raw.get("pubtime") or raw.get("createtime")
        rows.append(_item(url, title, date, "中国新闻网", kind, raw.get("content_without_tag"),
                          "发布时间" if raw.get("pubtime") else "索引时间"))
    return _unique(rows, not data and bool(re.search(r"\btotalNum\s*=\s*0\s*;", text)))


def parse_video(text):
    data = json.loads(text)
    if not isinstance(data, dict) or not isinstance(data.get("list"), list):
        raise ValueError("节目列表无效")
    rows = []
    for item in data["list"][:30]:
        if not isinstance(item, dict):
            continue
        url = _url(item.get("urllink"), "cctv")
        if url and not re.search(r"/VIDE", url):
            continue
        title = item.get("all_title") or item.get("title")
        rows.append(_item(url, title, item.get("uploadtime"), "央视网", "视频", basis="上传时间"))
    return _unique(rows, not data["list"] and data.get("total") in (0, "0"))


class _CCTVResults(HTMLParser):
    """Only headline, short index snippet and release stamp from each search result."""

    def __init__(self):
        super().__init__()
        self.rows = []
        self.current = None
        self.part = ""

    def handle_starttag(self, tag, attrs):
        meta = dict(attrs)
        if tag == "span" and "lanmu1" in meta:
            self.current = {"url": _url(meta["lanmu1"], "cctv"), "title": "", "date": "", "note": ""}
        if self.current is not None:
            if tag == "a" and (meta.get("id") or "").startswith("web_content_"):
                self.part = "title"
            elif tag == "p" and meta.get("class") == "bre":
                self.part = "note"
            elif tag == "span" and meta.get("class") == "tim":
                self.part = "date"

    def handle_data(self, data):
        if self.part and self.current is not None and len(self.current[self.part]) < 1500:
            self.current[self.part] += data

    def handle_endtag(self, tag):
        if self.current is None:
            return
        if tag == "span" and self.part == "date":
            row = self.current
            url = row["url"]
            kind = "视频" if "/VIDE" in url else "图集" if "/PHO" in url else "报道"
            self.rows.append(_item(url, row["title"], row["date"], "央视网", kind, row["note"]))
            self.current = None
            self.part = ""
        elif (tag, self.part) in (("p", "note"), ("a", "title")):
            self.part = ""


def parse_web(text):
    parser = _CCTVResults()
    parser.feed(text)
    parser.close()
    return _unique(parser.rows, bool(re.search("未找到|没有找到|没有搜索到|没有搜到|没有检索到|没找到|找到约?0条", text)))


def _system_search(client, url):
    # The URL contains only a fixed search endpoint and form-encoded terms.
    # Read it from stdin to avoid putting a visitor's query in process listings.
    result = subprocess.run([client, "-q", "--proto", "=https", "--globoff",
                             "--max-time", "6", "--max-filesize", str(INDEX_LIMIT),
                             "--fail", "--silent", "--user-agent", CLIENT,
                             "--write-out", "\n%{http_code}", "--config", "-"],
                            input=('url = "' + url + '"\n').encode("ascii"),
                            capture_output=True, timeout=7, check=True)
    raw, _, status = result.stdout.rpartition(b"\n")
    if status != b"200":
        raise ValueError("未读到公开栏目")
    return decode_public(raw, INDEX_LIMIT)


def _read(desk, terms):
    url = search_url(desk, terms)
    # On Windows use the native trust store directly. Other hosts use Python.
    client = shutil.which("curl")
    if sys.platform == "win32" and client:
        return _system_search(client, url)
    request = urllib.request.Request(url, headers={"User-Agent": CLIENT, "Accept-Encoding": "gzip"})
    try:
        with urllib.request.build_opener(_NoRedirects).open(request, timeout=5) as response:
            raw = response.read(INDEX_LIMIT + 1)
    except urllib.error.HTTPError:
        raise
    except (urllib.error.URLError, ConnectionError, http.client.HTTPException, ssl.SSLEOFError) as exc:
        # Some hosts close the TLS connection on the first client. Never retry a
        # certificate error, redirect, refusal or HTTP status via a second client.
        reason = getattr(exc, "reason", exc)
        if isinstance(reason, (ssl.SSLCertVerificationError, ConnectionRefusedError, TimeoutError)):
            raise
        if not client:
            raise
        return _system_search(client, url)
    return decode_public(raw, INDEX_LIMIT)


PARSERS = {"web": parse_web, "news": parse_china, "recent": parse_china,
           "photo": parse_china, "video": parse_video}


def _fetch_one(desk, terms):
    if not GATE.acquire(timeout=1):
        raise TimeoutError("暂时繁忙")
    try:
        if desk == "reports":
            snap = CHANNELS["reports"].read()
            if snap.failed:
                raise ConnectionError("调查报告目录未连通")
            rows = [dict(url=r.url, title=r.title, date=r.published, publisher="应急管理部",
                         kind="评估报告" if "评估报告" in r.title else "调查报告", note="",
                         basis="目录日期", origin="公开目录") for r in snap.rows]
            return rows, snap.fetched
        return PARSERS[desk](_read(desk, terms)), datetime.now(BEIJING).strftime("%Y-%m-%d %H:%M")
    finally:
        GATE.release()


def search_public(terms, previous=None):
    """Return independent results. A failed publisher cannot erase a different one."""
    query = public_name(terms)
    if not query:
        raise ValueError("请只输入公开事件名称")
    old = previous["sources"] if previous and previous.get("terms") == query else {}
    desks = {key: value[0] for key, value in DESKS.items()}
    desks["reports"] = REPORT_DESK

    def one(desk):
        try:
            rows, fetched = _fetch_one(desk, query)
        except (OSError, ValueError, EOFError, gzip.BadGzipFile, zlib.error, RecursionError,
                http.client.HTTPException, subprocess.SubprocessError):
            last = old.get(desk, {})
            return dict(name=desks[desk], failed=True, rows=last.get("rows", []),
                        fetched=last.get("fetched", ""))
        return dict(name=desks[desk], failed=False, rows=rows, fetched=fetched)

    with ThreadPoolExecutor(max_workers=len(desks)) as pool:
        sources = dict(zip(desks, pool.map(one, desks)))
    return dict(terms=query, sources=sources)
