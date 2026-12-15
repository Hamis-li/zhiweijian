"""Read the bundled regional USGS sample. No network or live-feed fallback."""
from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import re

import streamlit as st

from data_online import USGS_EVENT, _number, _text


ARCHIVE = Path(__file__).with_name("data_archive") / "usgs_archive_2000_2026.jsonl"
BOUNDS = (70, 15, 140, 55)
MIN_MAG = 4.5
CATALOG = "https://earthquake.usgs.gov/earthquakes/search/"
EXAMPLES = {
    "四川泸定": (2022, (101, 29, 103, 31), "us7000i59t"),
    "四川汶川": (2008, (102, 30, 105, 33), "usp000g650"),
    "甘肃积石山": (2023, (101, 34, 104, 37), "us7000ljvg"),
}
_ALIASES = {ref: name for name, (_, _, ref) in EXAMPLES.items()}


def _event(row):
    if not (isinstance(row, dict) and row.get("source") == "USGS" and row.get("subtype") == "地震"):
        return None
    ref, stamp = row.get("id"), row.get("date")
    if not isinstance(ref, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", ref):
        return None
    if not isinstance(stamp, str) or not re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d", stamp):
        return None
    try:
        instant = datetime.fromisoformat(stamp).replace(tzinfo=timezone.utc)
    except ValueError:
        return None
    mag, lon, lat = (_number(row.get(k)) for k in ("magnitude", "lon", "lat"))
    west, south, east, north = BOUNDS
    if (not 2000 <= instant.year <= 2026 or mag is None or mag < MIN_MAG
            or lon is None or lat is None or not west <= lon <= east or not south <= lat <= north):
        return None
    # The file carries minute precision. Keep it in the display and both exports.
    return {
        "id": ref, "category": "地震", "title": _text(row.get("title")),
        "desc": _ALIASES.get(ref, ""), "region": _text(row.get("place")),
        "time_ms": int(instant.timestamp()) * 1000, "date": stamp + " UTC", "precision": "minute",
        "lat": lat, "lon": lon, "magnitude": mag, "depth_km": None,
        "updated": None, "updated_ms": None, "network": "", "status": "", "mag_type": "",
        "source": "USGS 历史样本", "source_url": USGS_EVENT + ref,
    }


def _parse(lines):
    events = {}
    quality = {"total": 0, "invalid": 0, "duplicate": 0}
    for line in lines:
        if not line.strip():
            continue
        quality["total"] += 1
        try:
            event = _event(json.loads(line))
        except (ValueError, RecursionError):
            event = None
        if not event:
            quality["invalid"] += 1
        elif event["id"] in events:
            quality["duplicate"] += 1
        else:
            events[event["id"]] = event
    if not events:
        raise ValueError("本地地震样本没有可用记录")
    # The first page always includes the strongest observation in the selected area.
    rows = sorted(events.values(), key=lambda e: (-e["magnitude"], -e["time_ms"], e["id"]))
    dates = [e["date"][:10] for e in rows]
    return {
        "archive": {
            "filename": ARCHIVE.name, "bounds_wsen": BOUNDS, "min_mag": MIN_MAG,
            "first": min(dates), "last": max(dates), "timezone": "UTC", "precision": "minute",
        },
        "source": CATALOG, "earthquakes": rows, "quality": quality, "count": len(rows),
        "generated_ms": None, "fetched_ms": None, "generated_at": None, "fetched_at": None,
        "typhoon_tracks": [], "typhoon_source": None,
    }


@st.cache_data(max_entries=1, show_spinner="正在读取本地 USGS 历史样本…")
def _load(modified_ns, size):
    """Use file metadata as the cache key so an updated archive is read again."""
    with ARCHIVE.open("rb") as stream:
        return _parse(stream)


def load_archive():
    info = ARCHIVE.stat()
    return _load(info.st_mtime_ns, info.st_size)
