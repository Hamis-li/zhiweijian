"""Bounded HTTPS fallback only for fixed public data, with no visitor input."""
import gzip
import io
import re
import shutil
import subprocess
import zlib

from watch_sources import FEEDS

USGS_FEED = "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_week.geojson"
INDEX_LIMIT = 1_000_000
CATALOG_LIMIT = 12_000_000
CLIENT = "Zhiweijian/1.0 (+https://github.com/Hamis-li/zhiweijian)"


def decode_public(raw, limit, *, key=None):
    if len(raw) > limit:
        raise ValueError("响应过大")
    if raw.startswith(b"\x1f\x8b"):
        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
            raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("响应解压后过大")
    # The Gansu regional publisher currently declares GB2312. Only use a compatible
    # decoder on that bounded public page, never for JSON or another publisher.
    if key == "news" and re.search(br"""<meta\b[^>]*charset\s*=\s*['"]?(?:gb2312|gbk|gb18030)\b""",
                                   raw[:4096], re.IGNORECASE):
        return raw.decode("gb18030")
    return raw.decode("utf-8-sig")


def system_text(key, timeout=6):
    url = USGS_FEED if key == "usgs" else FEEDS[key][1]
    limit = CATALOG_LIMIT if key == "usgs" else INDEX_LIMIT
    client = shutil.which("curl")
    if not client:
        raise ConnectionError("备用 HTTPS 客户端不可用")
    # Disable user config, preserve TLS verification, and never follow redirects.
    try:
        response = subprocess.run([
            client, "-q", "--proto", "=https", "--max-time", str(timeout),
            "--max-filesize", str(limit), "--fail", "--silent", "--show-error",
            "--user-agent", CLIENT, "--", url,
        ], check=True, capture_output=True, timeout=timeout + 1)
        return decode_public(response.stdout, limit, key=key)
    except (OSError, ValueError, EOFError, zlib.error, subprocess.SubprocessError) as exc:
        raise ConnectionError("未取得有效公开资料") from exc
