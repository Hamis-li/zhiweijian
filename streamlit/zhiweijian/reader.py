"""Shared public dataset and navigation for the desktop reader."""
import base64
from functools import lru_cache
from pathlib import Path

import streamlit as st

from disaster_history import load_events
from dossiers import DOSSIERS
from zhengzhou_report import REPORT
from public_routes import EVENT_IDS
from watch_sources import APP, EXTRACTOR, GALLERY
from topic_catalog import catalog

BASE = Path(__file__).parent
HTML = '<div id="desk" lang="zh-CN"></div>'


@lru_cache(maxsize=10)
def _asset(name):
    kind = {".jpg": "jpeg", ".png": "png", ".webp": "webp"}[Path(name).suffix]
    return f"data:image/{kind};base64," + base64.b64encode((BASE / "art" / name).read_bytes()).decode()


EXTRAS = {
    "luding-2022": "luding-usgs.jpg",
    "jishishan-2023": "jishishan-usgs.jpg",
    "zhouqu-2010": "zhouqu-eo1.jpg",
    "mangkhut-2018": "mangkhut-tko.png",
    "doksuri-2023": "doksuri-modis.jpg",
}


def public_data(view="home", dark=False, start=None, location=None, image_key=None, *, asset=_asset):
    # Only send public records, never items from a user's review workspace.
    return {"dossiers": DOSSIERS, "report": REPORT, "records": load_events(),
            "catalogue": catalog(),
            "cover": asset("rain.webp"), "plates": asset("plates.webp"),
            "view": view, "dark": dark, "start": start, "location": location or {},
            "eventIds": EVENT_IDS, "app": APP, "extractor": EXTRACTOR, "gallery": GALLERY,
            "photos": {"street": asset("zhengzhou-20210720.jpg"),
                       "morning": asset("zhengzhou-songshan.jpg"),
                       "imageKey": image_key, "available": list(EXTRAS),
                       "extra": asset(EXTRAS[image_key]) if image_key in EXTRAS else None}}


def route_jump(value, records):
    if isinstance(value, dict) and value.get("view") == "topic":
        request = {k: value.get(k) for k in ("name", "terms", "online", "local")} if value.get("name") else {}
        return {"next_module": "事件跟踪", "watch_entry": "生成专题", "topic_request": request}
    if value in ("watch", "reports"):
        return {"next_module": "事件跟踪", "watch_entry": "会宁地震" if value == "watch" else "调查报告"}
    if isinstance(value, dict) and value.get("view") == "search" and isinstance(value.get("query"), str):
        return {"next_module": "事件跟踪", "watch_entry": "查其他事件",
                "watch_prefill": " ".join(value["query"].split())[:90]}
    if value == "home":
        return {"next_module": "研究首页"}
    if isinstance(value, str) and any(r["id"] == value for r in records):
        return {"next_module": "📚 灾害案例库", "research_id": value}
    if isinstance(value, dict) and isinstance(value.get("key"), str) and value["key"] in {d["key"] for d in DOSSIERS}:
        if value.get("view") == "home" and value.get("section") == "photos":
            return {"next_module": "研究首页", "read_key": value["key"],
                    "reader_location": {"section": "photos"}}
        if value.get("view") in ("home", "compare"):
            return {"next_module": "双案对照" if value["view"] == "compare" else "研究首页",
                    "read_key": value["key"]}
    return {}


READER_SCRIPTS = ("brief.js", "topic_model.js", "reader_model.js", "reader_home.js", "reader_photos.js",
                  "reader_article.js", "reader.js")


def reader_js():
    return "\n".join((BASE / f).read_text(encoding="utf-8") for f in READER_SCRIPTS)


def render_reader(view, dark):
    reader = st.components.v2.component(
        "zhiweijian.research", html=HTML,
        css=(BASE / "reader.css").read_text(encoding="utf-8"),
        js=reader_js(),
    )
    start = st.session_state.pop("read_key", None)
    location = st.session_state.pop("reader_location", {})
    if start in EXTRAS and location.get("section") == "photos":
        st.session_state.image_key = start
    if view == "compare" or (start and start not in EXTRAS):
        st.session_state.pop("image_key", None)
    data = public_data(view, dark, start, location, st.session_state.get("image_key"))
    result = reader(key="reader_" + view, data=data, on_jump_change=lambda: None)
    if dest := route_jump(result.jump, data["records"]):
        st.session_state.update(dest)
        st.rerun()
