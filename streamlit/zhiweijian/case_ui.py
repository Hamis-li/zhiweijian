"""Streamlit 案例检索、人工审核与个人版本管理。"""
import json
from datetime import date
from uuid import uuid4

import streamlit as st

from case_review import MAX_SIZE, add_bundle, collect_events, replay, review, search
from disaster_history import CATEGORIES, load_events


def _download(label, data, name):
    st.download_button(label, json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8"),
                       file_name=name, mime="application/json", on_click="ignore")


def _label(event):
    return f"{event['date']} · {event['province']} · {event['name']}  ({event['id']})"


def _evidence(item, number=None):
    st.text(item["title"])
    if item["source_id"]:
        st.text("文章编号 " + item["source_id"])
    if item["source_url"]:
        st.text(item["source_url"])
        label = f"查看材料 {number} 原文 ↗" if number else "查看材料原文 ↗"
        st.link_button(label, item["source_url"])
    else:
        st.caption("未提供原文链接，请另行核对来源。")
    for point in item["evidence"]:
        st.markdown(f"**{point['dimension']}**")
        st.text(point["claim"])
        st.text("引文  “" + point["quote"] + "”")


def _timeline(events):
    keyword = st.text_input("检索事件、来源或引文", placeholder="如 舟曲 泥石流，空格分隔的词需同时命中")
    left, right = st.columns(2)
    province = left.selectbox("地区", [None] + sorted({e["province"] for e in events}),
                              format_func=lambda s: s or "全部地区")
    category = right.selectbox("灾害类别", [None] + sorted({e["category"] for e in events}),
                               format_func=lambda s: s or "全部类别")
    dates = dict(value=None, min_value=date(1900, 1, 1), max_value=date(2100, 12, 31))
    start = left.date_input("起始日期", **dates)
    end = right.date_input("截止日期", **dates)
    linked = st.checkbox("只看已关联审核材料的记录")
    try:
        rows = search(events, keyword, province=province, category=category, linked=linked,
                      start=start and start.isoformat(), end=end and end.isoformat())
    except ValueError as exc:
        st.warning(str(exc))
        return
    if not rows:
        st.info("没有匹配的记录。可清空关键词、日期或取消筛选。")
        return
    if st.toggle("查看案例地图"):
        from case_atlas import render_atlas
        rows = render_atlas(rows)
        if not rows:
            return
    st.caption(f"共 {len(rows)} 条记录 · {rows[0]['date']} 至 {rows[-1]['date']} · "
               "按日期升序排列。同一灾害可能有多条编纂记录。")
    st.dataframe([{"日期": e["date"], "地区": e["province"], "事件": e["name"],
                   "类别": e["category"], "审核材料数": len(e["sources"]), "编号": e["id"]}
                  for e in rows], hide_index=True, width="stretch")
    _download("下载筛选结果和来源", {"schema": "zhiweijian.timeline.v1", "events": rows},
              "知危鉴_时间线.json")
    event = st.selectbox("核对事件和材料", rows, format_func=_label, index=len(rows) - 1)
    with st.container(border=True):
        st.text(_label(event))
        if event.get("source"):
            st.text("编纂来源  " + event["source"])
            if event.get("source_url"):
                st.link_button("打开编纂来源 ↗", event["source_url"])
            st.caption("部分链接指向机构栏目，请按事件和日期核对原始通报。")
        else:
            st.caption("本次会话新增的案例，未写入编纂集。")
        related = [e for e in events if e["id"] != event["id"]
                   and e["date"] == event["date"] and e["province"] == event["province"]]
        if related:
            st.caption("同日同地区的其他记录，可并列核对。时间和地区相同不代表同一事件。")
            for other in related:
                st.text(_label(other))
                if other.get("source"):
                    st.text(other["source"])
                if other.get("source_url"):
                    st.link_button("查看另一出处 " + other["id"], other["source_url"])
    for number, source in enumerate(event["sources"], 1):
        with st.container(border=True):
            st.caption("人工关联的补充材料 · 知乎案例萃取助手")
            _evidence(source["material"], number)
            st.text("审核说明  " + source["note"])


def _choose_candidate(key, ref):
    st.session_state["case_target_" + key] = ref


def _candidates(key, material, by_id):
    from case_candidates import suggest_targets
    hints = suggest_targets(material, by_id.values())
    if not hints:
        st.caption("未找到足够的共同线索，可手动搜索事件或新建案例。")
        return
    with st.expander(f"可能相关的事件 · {len(hints)} 条", expanded=True):
        st.caption("仅按标题和引文中的线索推荐，可能遗漏或误匹配。请对照每一份出处，"
                   "选择候选只会填入下方事件栏。")
        for hint in hints:
            event = by_id[hint["id"]]
            with st.container(border=True):
                st.text(_label(event))
                if event.get("source"):
                    st.text("编纂来源  " + event["source"])
                st.text("匹配依据  " + " · ".join(hint["reasons"]))
                for warning in hint["conflicts"]:
                    st.warning(warning)
                st.button("选择候选 " + event["id"], key="suggest_" + key + event["id"],
                          on_click=_choose_candidate, args=(key, event["id"]))


def _audit(library, events):
    message = st.session_state.pop("case_notice", "")
    if message:
        st.success(message)
    st.caption("从知乎助手导出待审 JSON。每包最多 50 篇、2 MiB。导入前请移除敏感内容。"
               "上传的文件只用于本次会话，页面不会自动读取原文链接。")
    st.link_button("前往知乎案例萃取助手 ↗",
                   "https://zhihu-disaster-case-extractor-kqojwnlr7fdrzhesgew7ma.streamlit.app/")
    upload = st.file_uploader("选择待审案例包", type=["json"], key="case_file")
    if st.button("加入待审列表", disabled=upload is None):
        try:
            if upload.size > MAX_SIZE:
                raise ValueError("文件超过 2 MiB，请分批导出。")
            count = add_bundle(library, upload.getvalue())
            st.success(f"新增 {count} 篇，内容完全相同的材料已跳过。")
        except ValueError as exc:
            st.error(str(exc))
    if not library:
        st.info("还没有待审材料。可先到「时间线」检索编纂案例，或在「回放核对」中运行示例。")
        return
    pending = [key for key, item in library.items() if "target" not in item]
    done = [key for key in library if key not in pending]
    st.caption(f"待审 {len(pending)} 篇 · 已关联 {len(done)} 篇。离开前可在「保存与恢复」中保存审核版本。")

    def describe(key):
        return library[key]["material"]["title"] + " · " + key[:8]

    if pending:
        key = st.selectbox("选择待审材料", pending, format_func=describe)
        item = library[key]["material"]
        with st.container(border=True):
            _evidence(item)
        st.caption("请对照原文或权威通报，核对发生时间、地点和引文。导入文件本身无法证明内容真实。")
        by_id = {e["id"]: e for e in sorted(events, key=lambda e: e["date"], reverse=True)}
        _candidates(key, item, by_id)
        selected = st.selectbox("关联到哪条事件记录", ["new", *by_id], index=None,
                              placeholder="输入地名、事件名或编号搜索，也可新建案例",
                              format_func=lambda ref: _label(by_id[ref]) if ref in by_id else "＋ 新建会话案例",
                              key="case_target_" + key)
        if selected in by_id:
            current = by_id[selected]
            st.text(_label(current))
            if current.get("source"):
                st.text(current["source"])
            if current.get("source_url"):
                st.link_button("对照编纂来源 ↗", current["source_url"])
            previous = [s["material"] for s in current["sources"]]
            quotes = {p["quote"] for p in item["evidence"]}
            if any((item[field] and item[field] == old[field])
                   for old in previous for field in ("source_id", "source_url")):
                st.warning("此记录已有相同来源的材料，请核对是否重复。")
            elif any(p["quote"] in quotes for old in previous for p in old["evidence"]):
                st.warning("此记录已有相同引文。请核对是否为转引，避免作为独立证据重复计数。")
        with st.form(f"case_review_{key}_{selected}"):
            if selected == "new":
                name = st.text_input("新案例名称", max_chars=120)
                when = st.date_input("事件发生日期", value=None, min_value=date(1900, 1, 1), max_value=date.today())
                region = st.text_input("省份或地区", max_chars=40)
                kind = st.selectbox("新案例类别", CATEGORIES + ["其他"], index=None)
            note = st.text_input("审核说明", max_chars=300, placeholder="例如核对过的通报、日期或来源差异")
            confirmed = st.checkbox("我已核对来源和事件归属，确认在本次会话中关联")
            submit = st.form_submit_button("确认关联", type="primary")
        if submit:
            if selected is None:
                st.warning("请选择关联记录或新建案例。")
            elif not confirmed or not note.strip():
                st.warning("请填写审核说明并勾选确认。")
            elif selected == "new" and not (name.strip() and when and region.strip() and kind):
                st.warning("请选择已有记录，或填写新案例的名称、日期、地区和类别。")
            else:
                if selected == "new":
                    target = {"id": "session-" + uuid4().hex, "date": when.isoformat(), "name": name.strip(),
                              "province": region.strip(), "category": kind}
                else:
                    target = by_id[selected]
                review(library, key, target=target, note=note)
                st.session_state.case_notice = "已关联。可在「时间线」中勾选「只看已关联审核材料的记录」核对并下载。"
                st.rerun()
        if st.button("移除此条待审材料", key="case_drop_" + key):
            del library[key]
            st.rerun()
    if done:
        with st.expander("已关联材料与撤回"):
            key = st.selectbox("已关联材料", done, format_func=describe)
            entry = library[key]
            st.text(_label(entry["target"]))
            st.text("审核说明  " + entry["note"])
            if st.button("撤回关联，退回待审"):
                library[key] = {"material": entry["material"]}
                st.session_state.case_notice = "材料已退回待审，时间线已移除相应关联。"
                st.rerun()


def _replay(curated):
    st.caption("用固定的检索条件核对记录编号、日期顺序和来源字段。只使用项目编纂集，不读取上传内容。")
    if st.button("运行全部回放", type="primary"):
        results = replay(curated)
        passed = sum(r["passed"] for r in results)
        st.metric("通过场景", f"{passed} / {len(results)}")
        for r in results:
            with st.container(border=True):
                st.markdown(("**通过**" if r["passed"] else "**待检查**") + "　" + r["name"])
                st.text("筛选条件  " + " · ".join(r["filters"].values()))
                st.text("预期顺序  " + (" → ".join(r["expected"]) or "无记录"))
                st.text("实际顺序  " + (" → ".join(r["actual"]) or "无记录"))
                st.caption(f"来源链接字段完整 {sum(bool(s) for s in r['sources'])} / {len(r['actual'])} 条")
        _download("下载回放明细", results, "知危鉴_回放结果.json")
    st.caption("这是本项目的离线回归检查，未核实外链可访问性，也不代表 DORA 官方评测成绩。")


def render_cases():
    st.title("灾害案例库")
    st.caption("编纂记录与个人补充材料分开管理。审核不改变预警、归档或灾害统计。离开前请主动保存。")
    library = st.session_state.setdefault("case_library", {})
    curated = load_events()
    mode = st.radio("案例工具", ["时间线", "导入与审核", "保存与恢复", "回放核对"], horizontal=True)
    if mode == "保存与恢复":
        from case_vault import render_versions
        render_versions(library, curated)
        return
    st.session_state.pop("case_preview", None)
    if mode == "回放核对":
        _replay(curated)
        return
    events = collect_events(curated, library)
    if mode == "时间线":
        _timeline(events)
    else:
        _audit(library, events)
