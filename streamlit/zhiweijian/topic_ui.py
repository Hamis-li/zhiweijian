"""Streamlit bridge. User-added links and editorial selections stay in the browser."""
import time
from pathlib import Path

import streamlit as st

from topic_catalog import catalog
from topic_online import public_name, search_public

BASE = Path(__file__).parent
TOPIC_SCRIPTS = ("topic_model.js", "topic_document.js", "topic_view.js")
ENTRY = """
export default function mount({parentElement, data, setTriggerValue}) {
  const root = parentElement.querySelector("#case-builder")
  const openBook = event => setTriggerValue("open", event.book || event.id)
  return mountTopic(root, {...data,openBook}, request => setTriggerValue("lookup", {...request,nonce:Date.now()}))
}
"""


def prepare(request, previous=None, *, now=None):
    """Keep the last successful match only for the same session, name and terms."""
    if not isinstance(request, dict):
        return {}
    name = public_name(request.get("name"))
    terms = public_name(request.get("terms"))
    if not name:
        return {"error": "请输入公开事件名称，不要填写个人信息或网址。"}
    result = {"name": name, "local": request.get("local") is True}
    if request.get("online") is not True or result["local"] or not terms:
        return result
    stamp = time.monotonic() if now is None else now
    old = previous if previous and previous.get("name") == name else {}
    live = old.get("live")
    if live and live["terms"] == terms and stamp - old.get("checked", 0) < 30:
        return {**old, "error": "沿用 30 秒内已读取的结果。稍后可重新生成。"}
    result["live"] = search_public(terms, live)
    result["checked"] = stamp
    return result


def show_builder(dark=False):
    if "topic_request" in st.session_state:
        request = st.session_state.pop("topic_request")
        if request:
            with st.spinner("正在整理公开资料…"):
                st.session_state.topic_snapshot = prepare(request, st.session_state.get("topic_snapshot"))
        else:
            st.session_state.pop("topic_snapshot", None)
    css = (BASE / "topic.css").read_text(encoding="utf-8")
    scripts = "\n".join((BASE / name).read_text(encoding="utf-8") for name in TOPIC_SCRIPTS)
    component = st.components.v2.component("zhiweijian.topic",
                                         html='<div id="case-builder" lang="zh-CN"></div>',
                                         css=css, js=scripts + ENTRY)
    snapshot = st.session_state.get("topic_snapshot", {})
    payload = {key: snapshot[key] for key in ("name", "local", "live", "error") if key in snapshot}
    library = catalog()
    result = component(key="case_file", data={"pack": payload, "catalogue": library,
                       "dark": dark, "css": css}, on_lookup_change=lambda: None, on_open_change=lambda: None)
    if isinstance(result.lookup, dict):
        nonce = result.lookup.get("nonce")
        if isinstance(nonce, int) and nonce != st.session_state.get("last_topic_action"):
            st.session_state.last_topic_action = nonce
            st.session_state.topic_request = result.lookup
            st.rerun()
    if result.open == "huining":
        st.session_state.watch_entry = "会宁地震"
        st.rerun()
    if isinstance(result.open, str) and result.open and any(e["book"] == result.open for e in library["events"]):
        st.session_state.next_module = "研究首页"
        st.session_state.read_key = result.open
        st.rerun()
