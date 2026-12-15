"""纯在线数据获取与整合层。

- 地震：USGS（实时，全球）
- 天气：Open-Meteo（在线地理编码 + 实时）
- 在线请求失败时不自动替换数据。手动选择的历史样本由 quake_archive 独立读取。
- 气旋轨迹：日本气象厅 2026 年历史最佳路径，无内置替补
"""
import gzip
import http.client
import re
import ssl
import time
import urllib.error
import zlib
from datetime import datetime, timezone
from math import isfinite
from typing import List, Optional
import json
import urllib.request
import urllib.parse

import streamlit as st

from public_http import USGS_FEED, system_text


# ---------------------------------------------------------------------------
# 在线抓取
# ---------------------------------------------------------------------------
def _transient_reset(error):
    if isinstance(error, urllib.error.URLError):
        error = error.reason
    return (isinstance(error, (ConnectionResetError, ssl.SSLEOFError))
            or isinstance(error, ssl.SSLError) and not isinstance(error, ssl.SSLCertVerificationError)
            and "EOF" in str(error).upper())


def _http_text(url: str, timeout: int = 6, referer: str = "") -> Optional[str]:
    """One short retry for a dropped connection. Keep urllib's TLS verification."""
    headers = {"User-Agent": "zhiweijian/1.0 (online)", "Accept-Encoding": "gzip"}
    if referer:
        headers["Referer"] = referer
    req = urllib.request.Request(url, headers=headers)
    deadline = time.monotonic() + timeout
    wait = timeout
    for attempt in range(2):
        try:
            with urllib.request.urlopen(req, timeout=wait) as r:
                payload = r.read()
                if getattr(r, "headers", {}).get("Content-Encoding", "").lower() == "gzip":
                    payload = gzip.decompress(payload)
                return payload.decode("utf-8")
        except (OSError, http.client.HTTPException, EOFError, UnicodeError, zlib.error) as exc:
            remaining = deadline - time.monotonic()
            if attempt and url == USGS_FEED and remaining >= 1 and _transient_reset(exc):
                try:
                    return system_text("usgs", timeout=min(5, int(remaining)))
                except ConnectionError:
                    return None
            wait = min(2, remaining)
            if attempt or wait <= 0 or not _transient_reset(exc):
                return None
    return None


def _http_json(url: str, timeout: int = 6, referer: str = "") -> Optional[dict]:
    text = _http_text(url, timeout, referer)
    if not text:
        return None
    try:
        return json.loads(text)
    except (ValueError, RecursionError):
        return None


# ---------------------------------------------------------------------------
# USGS 地震（在线）
# ---------------------------------------------------------------------------
USGS_EVENT = "https://earthquake.usgs.gov/earthquakes/eventpage/"


def utc_text(epoch_ms):
    """USGS GeoJSON uses Unix milliseconds, including in metadata.generated."""
    if type(epoch_ms) is not int:
        return None
    try:
        dt = datetime.fromtimestamp(epoch_ms / 1000, tz=timezone.utc)
    except (ValueError, OverflowError, OSError):
        return None
    return dt.strftime("%Y-%m-%d %H:%M:%S UTC")


def _number(value):
    if type(value) in (int, float):
        try:
            if isfinite(value):
                return value
        except OverflowError:
            pass
    return None


def _text(value):
    return " ".join(value.split()) if isinstance(value, str) else ""


def _quake(feature, props, ref):
    geometry = feature.get("geometry")
    if not isinstance(geometry, dict) or geometry.get("type", "Point") != "Point":
        return None
    coords = geometry.get("coordinates")
    if not isinstance(coords, (tuple, list)) or len(coords) < 2:
        return None
    lon, lat = map(_number, coords[:2])
    mag = _number(props.get("mag"))
    occurred = utc_text(props.get("time"))
    if (not occurred or mag is None or lon is None or lat is None
            or not -90 <= lat <= 90 or not -180 <= lon <= 180):
        return None
    region = _text(props.get("place"))
    updated = utc_text(props.get("updated"))
    # Restrict links to the matching event ID. Never render a URL from an arbitrary host.
    expected = USGS_EVENT + ref
    url = _text(props.get("url")).rstrip("/")
    return {
        "id": ref, "category": "地震" if props.get("type") == "earthquake" else "未标明类型",
        "title": f"M{mag} · {region or '地点未标注'}", "desc": _text(props.get("title")),
        "time_ms": props["time"], "date": occurred, "updated": updated,
        "updated_ms": props["updated"] if updated else None,
        "lat": lat, "lon": lon, "depth_km": _number(coords[2]) if len(coords) > 2 else None,
        "magnitude": mag, "mag_type": _text(props.get("magType")), "region": region,
        "status": _text(props.get("status")), "network": _text(props.get("net")),
        "source": "USGS", "source_url": expected if url == expected else "",
    }


def _read_week(data, fetched_ms):
    if (not isinstance(data, dict) or not isinstance(data.get("features"), list)
            or data.get("type", "FeatureCollection") != "FeatureCollection"):
        raise ConnectionError("USGS 周报不可用")
    meta = data.get("metadata", {})
    if not isinstance(meta, dict) or meta.get("status", 200) != 200:
        raise ConnectionError("USGS 周报状态异常")
    raw = data["features"]
    events, withdrawn = {}, set()
    counts = dict(total=len(raw), invalid=0, other=0, deleted=0, duplicate=0)
    reported = meta.get("count", len(raw))
    if type(reported) is not int or reported != len(raw):
        if not raw:
            raise ConnectionError("USGS 周报记录数不符且未收到记录")
        counts["reported"] = reported if type(reported) is int and reported >= 0 else None
    for feature in raw:
        ref = feature.get("id") if isinstance(feature, dict) else None
        props = feature.get("properties") if isinstance(feature, dict) else None
        if not (isinstance(ref, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,128}", ref)
                and isinstance(props, dict) and feature.get("type", "Feature") == "Feature"):
            counts["invalid"] += 1
            continue
        if props.get("status") == "deleted" or ref in withdrawn:
            withdrawn.add(ref)
            counts["deleted"] += 1 + int(events.pop(ref, None) is not None)
            continue
        if data.get("type") == "FeatureCollection" and not props.get("type"):
            counts["invalid"] += 1
            continue
        if props.get("type") not in (None, "", "earthquake"):
            counts["other"] += 1
            continue
        event = _quake(feature, props, ref)
        if event is None:
            counts["invalid"] += 1
            continue
        if ref in events:
            counts["duplicate"] += 1
            if (events[ref]["updated_ms"] or 0) >= (event["updated_ms"] or 0):
                continue
        events[ref] = event
    if raw and counts["invalid"] == len(raw):
        raise ConnectionError("USGS 周报没有可解析的记录")
    generated = utc_text(meta.get("generated"))
    return {
        "earthquakes": sorted(events.values(), key=lambda e: (-e["time_ms"], e["id"])),
        "fetched_ms": fetched_ms, "fetched_at": utc_text(fetched_ms),
        "generated_ms": meta["generated"] if generated else None, "generated_at": generated,
        "quality": counts,
    }


class _PartialWeek(Exception):
    """Return usable observations to this view without caching incomplete data."""


@st.cache_data(ttl=600, show_spinner="正在读取 USGS 近七日地震目录…")
def _usgs_week():
    data = _http_json(USGS_FEED)
    week = _read_week(data, int(datetime.now(timezone.utc).timestamp() * 1000))
    if not week["earthquakes"] or "reported" in week["quality"] or week["quality"]["invalid"]:
        raise _PartialWeek(week)
    return week


def usgs_dataset(min_mag: float = 4.5) -> dict:
    """返回筛选后的周报和实际抓取时间，抓取失败时用 None 标记时间。"""
    try:
        data = _usgs_week()
    except _PartialWeek as exc:
        data = exc.args[0]
    except ConnectionError:
        return {"earthquakes": [], "fetched_at": None, "count": 0}
    eq = [e for e in data["earthquakes"] if e["magnitude"] >= min_mag]
    return {**data, "earthquakes": eq, "count": len(eq)}


def fetch_usgs(min_mag: float = 4.5) -> List[dict]:
    return usgs_dataset(min_mag)["earthquakes"]


# ---------------------------------------------------------------------------
# Open-Meteo 天气（在线）
# ---------------------------------------------------------------------------
WEATHER_FIELDS = (
    ("temperature_2m", "2 米气温", "°C", -273.15, None),
    ("wind_speed_10m", "10 米风速", "m/s", 0, None),
    ("precipitation", "降水量", "mm", 0, None),
    ("relative_humidity_2m", "2 米相对湿度", "%", 0, 100),
)


def weather_point(lat, lon):
    lat, lon = _number(lat), _number(lon)
    if lat is None or lon is None or not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None
    return lat, lon


def weather_time(stamp):
    if not isinstance(stamp, str) or not re.match(r"^\d{4}-\d\d-\d\d[T ]\d\d:\d\d", stamp):
        return None
    try:
        return datetime.fromisoformat(stamp)
    except ValueError:
        return None


def weather_values(row):
    """按各自单位校验四项指标。无效读数留空，保留实际返回的 0。"""
    values = {}
    for key, _, _, low, high in WEATHER_FIELDS:
        n = _number(row.get(key))
        if n is None or n < low or (high is not None and n > high):
            n = None
        values[key] = n
    return values


def weather_direction(angle, speed):
    degree = _number(angle)
    return degree if speed and degree is not None and 0 <= degree <= 360 else None


@st.cache_data(ttl=600, max_entries=256)
def _geocode(city: str) -> tuple:
    q = urllib.parse.urlencode({"name": city, "count": 1, "language": "zh"})
    d = _http_json(f"https://geocoding-api.open-meteo.com/v1/search?{q}")
    try:
        r = d["results"][0]
        if isinstance(r["latitude"], bool) or isinstance(r["longitude"], bool):
            raise ValueError
        lat, lon = float(r["latitude"]), float(r["longitude"])
    except (IndexError, KeyError, TypeError, ValueError, OverflowError) as exc:
        raise ConnectionError("城市坐标不可用") from exc
    if weather_point(lat, lon) is None:
        raise ConnectionError("城市坐标超出范围")
    return lat, lon, _text(r.get("name")) or city


def geocode_online(city: str) -> Optional[tuple]:
    """查询城市坐标。只缓存有效结果，失败后允许立即重试。"""
    city = _text(city)
    if len(city) < 2:
        return None
    try:
        return _geocode(city)
    except ConnectionError:
        return None


class _PartialWeather(Exception):
    """可展示部分指标，但不把缺测结果缓存十分钟。"""


@st.cache_data(ttl=600, max_entries=256, show_spinner="正在查询 Open-Meteo 当前天气…")
def _current_weather(lat: float, lon: float) -> dict:
    q = urllib.parse.urlencode({
        "latitude": lat, "longitude": lon,
        "current": "temperature_2m,wind_speed_10m,wind_direction_10m,precipitation,relative_humidity_2m",
        "timezone": "auto", "wind_speed_unit": "ms",
        "temperature_unit": "celsius", "precipitation_unit": "mm",
    })
    d = _http_json(f"https://api.open-meteo.com/v1/forecast?{q}")
    cur = d.get("current") if isinstance(d, dict) else None
    if not isinstance(cur, dict) or weather_time(cur.get("time")) is None:
        raise ConnectionError("Open-Meteo 当前天气暂不可用")
    units = d.get("current_units", {})
    if not isinstance(units, dict) or units.get("time", "iso8601") != "iso8601":
        raise ConnectionError("Open-Meteo 时间或单位信息不可用")
    values = weather_values(cur)
    mismatches = []
    for key, label, unit, *_ in WEATHER_FIELDS:
        if units.get(key, unit) != unit:
            values[key] = None
            mismatches.append(label)
    if all(n is None for n in values.values()):
        raise ConnectionError("Open-Meteo 当前天气数据不完整")
    # https://open-meteo.com/en/docs 的 current.interval 为累计或平均向前回看的秒数。
    interval, angle = cur.get("interval"), cur.get("wind_direction_10m")
    if units.get("interval", "seconds") not in ("s", "seconds"):
        interval = None
        mismatches.append("降水累计时长")
    if units.get("wind_direction_10m", "°") != "°":
        angle = None
        mismatches.append("10 米风向")
    grid = weather_point(d.get("latitude"), d.get("longitude"))
    zone = _text(d.get("timezone"))
    offset = d.get("utc_offset_seconds")
    result = {
        **values, "time": cur["time"], "unit_mismatches": mismatches,
        "wind_direction_10m": weather_direction(angle, values["wind_speed_10m"]),
        "interval": interval if type(interval) is int and interval > 0 else None,
        "timezone": zone if re.fullmatch(r"[A-Za-z][A-Za-z0-9_+/-]{0,79}", zone) else None,
        "utc_offset_seconds": offset if type(offset) is int and abs(offset) < 86400 else None,
        "grid_latitude": grid[0] if grid else None, "grid_longitude": grid[1] if grid else None,
    }
    invalid_optional = (
        ("interval" in cur and result["interval"] is None)
        or ("wind_direction_10m" in cur and values["wind_speed_10m"] and result["wind_direction_10m"] is None)
        or (("latitude" in d or "longitude" in d) and not grid)
        or ("timezone" in d and result["timezone"] is None)
        or ("utc_offset_seconds" in d and result["utc_offset_seconds"] is None)
    )
    if mismatches or invalid_optional or any(n is None for n in values.values()):
        result["partial"] = True
        raise _PartialWeather(result)
    return result


def fetch_weather(lat: float, lon: float, city: str = "") -> dict:
    if weather_point(lat, lon) is None:
        return {"available": False, "city": city, "error": "查询坐标不可用"}
    try:
        cur = _current_weather(lat, lon)
    except _PartialWeather as exc:
        cur = exc.args[0]
    except ConnectionError as exc:
        return {"available": False, "city": city, "error": str(exc)}
    return {
        **cur,
        "available": True,
        "city": city or f"({lat:.2f},{lon:.2f})",
        "source": "Open-Meteo (online)",
    }


# ---------------------------------------------------------------------------
# 在线整合：清洗 + 格式化 + 标准化（全部在内存中，不落盘）
# ---------------------------------------------------------------------------
# RSMC Tokyo Best Track Data. Historical archive, intentionally pinned to one season.
JMA_BEST_TRACK = "https://www.jma.go.jp/jma/jma-eng/jma-center/rsmc-hp-pub-eg/Besttracks/bst2026.txt"


def _jma_track(header, lines):
    """只有记录数、编号、UTC 时间和中心坐标都能核对的历史路径才用于制图。"""
    fields = header.split()
    if (len(fields) < 8 or fields[0] != "66666" or not re.fullmatch(r"26[0-9]{2}", fields[1])
            or fields[1] != fields[4] or not re.fullmatch(r"[0-9]{3}", fields[2])
            or len(lines) != int(fields[2]) or len(lines) < 2):
        return None
    name = " ".join(fields[7:-1])
    if name and not re.fullmatch(r"[A-Z0-9 .'-]{1,20}", name):
        return None
    try:
        revision = datetime.strptime(fields[-1], "%Y%m%d").date()
        points = []
        for line in lines:
            stamp, indicator, grade, y, x = line.split()[:5]
            if (indicator != "002" or not re.fullmatch(r"[0-9]{8}", stamp)
                    or grade not in {"2", "3", "4", "5", "6", "7", "9"}
                    or not re.fullmatch(r"[0-9]{3}", y) or not re.fullmatch(r"[0-9]{4}", x)):
                return None
            stamp = datetime.strptime("20" + stamp, "%Y%m%d%H")
            if stamp.year not in {2025, 2026, 2027} or stamp.date() > revision:
                return None
            time = stamp.strftime("%Y-%m-%d %H:00 UTC")
            lat, lon = int(y) / 10, int(x) / 10
            if not (0 <= lat <= 90 and 0 <= lon <= 360) or (points and time <= points[-1][0]):
                return None
            # Longitudes east of the date line can exceed 180 degrees in the source.
            points.append([time, lat, (int(x) - 3600) / 10 if lon > 180 else lon])
    except (ValueError, OverflowError):
        return None
    return {"id": fields[1], "name": name or fields[1], "points": points,
            "revision": revision.isoformat(), "source_url": JMA_BEST_TRACK}


def _parse_jma(raw):
    tracks = []
    header, lines = None, []
    for line in raw.splitlines() + ["66666 "]:
        if line.startswith("66666 "):
            if header:
                track = _jma_track(header, lines)
                if track:
                    tracks.append(track)
            header, lines = line, []
        elif line.strip():
            lines.append(line)
    return sorted(tracks, key=lambda t: t["points"][-1][0], reverse=True)


def _legacy_tracks(raw):
    """兼容旧版空格分隔格式。此格式没有可核对的路径档案，不投图或导出。"""
    seen = {}
    for line in raw.splitlines():
        parts = line.split()
        if len(parts) < 14 or parts[0].startswith("//"):
            continue
        try:
            name, seq = parts[4], parts[1]
            ts, lat, lon = parts[6], float(parts[10]), float(parts[11])
        except ValueError:
            continue
        if -90 <= lat <= 90 and -180 <= lon <= 180:
            key = f"{seq}{name}"
            seen.setdefault(key, {"id": key, "name": name, "source_url": "", "points": []})
            seen[key]["points"].append([ts, lat, lon])
    return list(seen.values())


@st.cache_data(ttl=600, show_spinner="正在读取 2026 年西北太平洋气旋历史路径…")
def fetch_typhoon_tracks_online() -> List[dict]:
    raw = _http_text(JMA_BEST_TRACK)
    if raw:
        tracks = _parse_jma(raw) if "66666 " in raw else _legacy_tracks(raw)
        if tracks:
            return tracks
    # Let the cache skip failures so an online retry does not wait for the TTL.
    raise ConnectionError("气旋历史档案暂不可用")


def build_dataset(min_mag: float = 4.5, *, include_usgs=True, include_typhoons=True) -> dict:
    """按开关加载，路径缺失或未通过格式检查时不提供替代数据。"""
    dataset = usgs_dataset(min_mag) if include_usgs else {
        "earthquakes": [], "fetched_at": None, "count": 0,
    }
    try:
        tracks = fetch_typhoon_tracks_online() if include_typhoons else []
    except ConnectionError:
        tracks = []
    tracks = [t for t in tracks if t.get("source_url") == JMA_BEST_TRACK]
    return {**dataset, "typhoon_tracks": tracks, "typhoon_source": JMA_BEST_TRACK if tracks else None}


# ---------------------------------------------------------------------------
# 应急方案模块（基于 GB/T 29639-2020；在线内置规范数据，无本地文件）
# 每个环节：触发条件 / 责任人 / 响应级别 / 处置步骤 / 流程链
# ---------------------------------------------------------------------------
EMERGENCY_PLANS = [
    {
        "name": "预警与报告",
        "trigger": "气象/地质/消防预警信号触发（蓝/黄/橙/红）或监测指标越限",
        "owner": "综合协调组（安全主管）",
        "level": "Ⅳ 蓝 ~ Ⅰ 红",
        "steps": [
            "接收并核实预警/监测信息，10 分钟内初判",
            "向总指挥报告（要素：时间/地点/类型/影响范围/已采取措施）",
            "按级别续报，每 30 分钟一次",
            "总指挥按规定向属地应急/消防/卫健报告",
        ],
        "flow": ["发现", "报告", "判级", "续报"],
        "flow_owners": ["第一发现人", "综合协调组", "总指挥", "综合协调组"],
    },
    {
        "name": "响应启动",
        "trigger": "预警升级至 Ⅲ/Ⅱ 级，或现场出现蔓延/被困/伤亡",
        "owner": "总指挥",
        "level": "Ⅲ 黄 / Ⅱ 橙",
        "steps": [
            "总指挥宣布启动对应级别响应",
            "各执行组按预案到位（抢险/医疗/警戒/后勤）",
            "开设现场指挥，统一调度",
            "必要时请求外部增援（119/120/110/供电燃气）",
        ],
        "flow": ["启动", "到位", "指挥", "增援"],
        "flow_owners": ["总指挥", "各组长", "现场指挥", "外部协调组"],
    },
    {
        "name": "疏散与警戒",
        "trigger": "火灾/踩踏/危化品等需人员撤离或现场封控",
        "owner": "抢险救援组 + 警戒保卫组",
        "level": "随响应级别",
        "steps": [
            "单向疏散、禁乘电梯、防踩踏",
            "疏散至集合点并清点人数",
            "设警戒线、控交通、保医疗通道",
            "安抚情绪、广播引导",
        ],
        "flow": ["疏散", "清点", "警戒", "安抚"],
        "flow_owners": ["疏散员", "疏散员", "警戒组", "综合协调组"],
    },
    {
        "name": "抢险与医疗",
        "trigger": "险情扩大、有人员受伤或被困",
        "owner": "抢险救援组 + 医疗救护组",
        "level": "Ⅱ 橙 / Ⅰ 红",
        "steps": [
            "断电断气、控制火源/泄漏源",
            "先救人：CPR/AED、脊柱固定、有限空间不盲目施救",
            "伤员分类送医（先重后轻）",
            "专业救援（危化/有限空间）由协议队伍执行",
        ],
        "flow": ["控源", "救人", "分类", "送医"],
        "flow_owners": ["抢险组", "医疗组", "医疗组", "外部救援队"],
    },
    {
        "name": "后期处置",
        "trigger": "险情受控、伤员送医、响应终止",
        "owner": "总指挥 + 综合协调组",
        "level": "恢复期",
        "steps": [
            "现场安全评估后恢复，损坏设施检测合格再投用",
            "善后：伤亡救治、家属联络、保险、损失统计",
            "48h 内事故初报 + 复盘，制定整改",
            "依据演练/事故教训修订预案",
        ],
        "flow": ["评估", "善后", "调查", "修订"],
        "flow_owners": ["抢险组", "综合协调组", "调查组", "安全主管"],
    },
]
