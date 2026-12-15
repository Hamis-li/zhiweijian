"""Streamlit 案例检索、人工审核与个人版本管理。"""
import json
from datetime import date
from pathlib import Path
from uuid import uuid4

import streamlit as st

from case_review import MAX_SIZE, collect_events, import_bundle, receipt, replay, review, search
from disaster_history import CATEGORIES, load_events
from dossiers import DOSSIERS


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


def _reset_search(event_id=None):
    # Clear the map as well as the visible controls before Streamlit creates them.
    state = st.session_state
    state.case_keyword = event_id or ""
    state.case_region = state.case_category = None
    state.case_start = state.case_end = None
    state.case_linked = state.case_show_map = False
    state.pop("case_atlas_regions", None)
    state.pop("case_record", None)
    if event_id:
        state.case_record = event_id


def _read_dossier(key):
    st.session_state.read_key = key
    st.session_state.next_module = "研究首页"


def _pick_result(ids):
    # Streamlit returns indices in the original data, even when the grid is sorted.
    picked = st.session_state.case_results["selection"]["rows"]
    if picked and 0 <= picked[0] < len(ids):
        st.session_state.case_record = ids[picked[0]]


def _record(event, events, dossier):
    with st.container(border=True):
        st.caption(f"{event['id']}　·　{event['date']}　·　已关联 {len(event['sources'])} 篇")
        if event.get("source"):
            st.subheader(event["name"], anchor=False)
            st.caption("　·　".join(filter(None, (event["province"], event["category"], event.get("subtype")))))
            st.write("**编纂来源**")
            st.write(event["source"])
            if event.get("source_url"):
                link = event["source_url"]
                label = "打开来源栏目 ↗" if link.endswith("/") else "打开编纂来源 ↗"
                st.link_button(label, link, help="部分链接指向机构栏目，请按事件和日期核对原始通报。")
            from watch_sources import event_search, search_links
            with st.container(horizontal=True):
                links = search_links(event_search(event["name"], event["date"]))
                for key in ("查新闻", "找图片", "找调查报告"):
                    st.link_button(key, links[key])
            if dossier:
                st.caption(f"专题  ·  {dossier['title']}  ·  {len(dossier['sources'])} 份资料")
                st.button("研读专题", type="primary", icon=":material/menu_book:",
                          on_click=_read_dossier, args=(dossier["key"],))
        else:
            # Private names and notes are plain text, never interpreted as Markdown.
            st.text(event["name"])
            st.text(f"{event['province']} · {event['category']}")
            st.caption("本次会话新增的案例，未写入编纂集。来源见下方审核材料。")

        related = [e for e in events if e["id"] != event["id"]
                   and e["date"] == event["date"] and e["province"] == event["province"]]
        if related:
            st.divider()
            st.markdown("**同日同地区的其他记录**")
            st.caption("来自全部记录。时间和地区相同不代表同一事件。")
            for other in related:
                st.text(_label(other))
                if other.get("source"):
                    st.text(other["source"])
                with st.container(horizontal=True):
                    st.button("核对记录 " + other["id"], on_click=_reset_search, args=(other["id"],),
                              help="清空原筛选，按编号检索这条记录。")
                    if other.get("source_url"):
                        st.link_button("查看另一出处 " + other["id"], other["source_url"])

    for number, source in enumerate(event["sources"], 1):
        with st.container(border=True):
            st.caption("人工关联的补充材料 · 知乎案例萃取助手")
            _evidence(source["material"], number)
            st.text("审核说明  " + source["note"])


def _timeline(events):
    target = st.session_state.pop("research_id", None)
    if target:
        if any(e["id"] == target for e in events):
            _reset_search(target)
        else:
            st.warning("未找到指定记录，请在当前资料中重新检索。")

    query, area, kind, reset = st.columns([2.7, 1.2, 1.2, 0.75], vertical_alignment="bottom")
    keyword = query.text_input("检索事件、来源或引文", key="case_keyword",
                               placeholder="如 舟曲 泥石流，空格分隔的词需同时命中")
    province = area.selectbox("地区", [None] + sorted({e["province"] for e in events}),
                              key="case_region", placeholder="全部地区", format_func=lambda s: s or "全部地区")
    category = kind.selectbox("灾害类别", [None] + sorted({e["category"] for e in events}),
                              key="case_category", placeholder="全部类别", format_func=lambda s: s or "全部类别")
    reset.button("重置", on_click=_reset_search, width="stretch", help="清空检索条件和地图选区")
    first, last, linked_only, atlas = st.columns([1.1, 1.1, 1.6, 1], vertical_alignment="bottom")
    dates = dict(value=None, min_value=date(1900, 1, 1), max_value=date(2100, 12, 31))
    start = first.date_input("起始日期", key="case_start", **dates)
    end = last.date_input("截止日期", key="case_end", **dates)
    linked = linked_only.checkbox("只看已关联审核材料的记录", key="case_linked")
    show_map = atlas.toggle("查看案例地图", key="case_show_map")
    try:
        rows = search(events, keyword, province=province, category=category, linked=linked,
                      start=start and start.isoformat(), end=end and end.isoformat())
    except ValueError as exc:
        st.warning(str(exc))
        return
    if not rows:
        st.info("没有匹配的记录。可用「重置」清空检索条件，或到「材料工作台」审核并关联材料。")
        return
    if show_map:
        from case_atlas import render_atlas
        rows = render_atlas(rows)
        if not rows:
            return

    by_id = {row["id"]: row for row in rows}
    ids = list(by_id)
    dossiers = {ref: d for d in DOSSIERS for ref in d["event_ids"] if ref in by_id}
    linked_count = sum(len(row["sources"]) for row in rows)
    period = rows[0]["date"]
    if rows[-1]["date"] != period:
        period += " 至 " + rows[-1]["date"]
    topics = len({d["key"] for d in dossiers.values()})
    st.caption(f"匹配 {len(rows)} 条记录　·　{period}　·　可研读 {topics} 个专题　·　已关联 {linked_count} 篇材料")
    listing, detail = st.columns([3, 2], gap="medium")
    with listing:
        if st.session_state.get("case_record") not in by_id:
            st.session_state.case_record = next(iter(dossiers), ids[0])
        selected = st.selectbox("核对事件和材料", ids, key="case_record",
                                format_func=lambda ref: _label(by_id[ref]))
        st.caption("在上方选择记录，或勾选表格左侧的方框。表格默认按日期升序。")
        selection = {"selection": {"rows": [ids.index(selected)]}}
        prior = st.session_state.get("case_results")
        if prior and prior["selection"]["rows"] != selection["selection"]["rows"]:
            st.session_state.case_results = selection
        st.dataframe([{"日期": e["date"], "地区": e["province"], "事件": e["name"],
                       "编号": e["id"], "类别": e["category"], "审核材料数": len(e["sources"]),
                       "编纂来源": e.get("source") or "本次会话"} for e in rows],
                     hide_index=True, width="stretch", height=min(354, 40 + len(rows) * 35),
                     key="case_results", selection_mode="single-row", selection_default=selection,
                     on_select=lambda: _pick_result(ids))
        if linked_count:
            st.caption("下载文件含当前结果中的审核材料、引文和审核说明。请妥善保管。")
        _download("下载筛选结果和来源", {"schema": "zhiweijian.timeline.v1", "events": rows},
                  "知危鉴_时间线.json")
    with detail:
        _record(by_id[selected], events, dossiers.get(selected))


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


def _progress(library):
    batch = st.session_state.get("last_case_batch", ())
    with st.expander("导出审核回执 · 回到知乎助手核对进度"):
        st.caption("回执只包含材料内容的数字摘要和当前关联状态，没有原文、标题、链接、事件名称或审核说明。"
                   "同一材料可借助摘要匹配，请仅在自己的项目间使用。")
        if not batch:
            st.info("当前没有最近导入批次。可以再次导入原待审包来选定范围，已有审核结果会保留。")
        all_items = st.checkbox("包含当前会话的全部材料", key="receipt_all")
        scope = list(library) if all_items else [k for k in batch if k in library]
        if not scope:
            if batch:
                st.info("最近导入的这批材料已移除。")
            return
        report = receipt(library, scope)
        linked = sum(e["state"] == "linked" for e in report["entries"])
        where = "本次会话" if all_items else "最近一次导入"
        st.caption(f"{where} · 已关联 {linked} 篇 · 待审 {len(scope) - linked} 篇。"
                   "撤回或重新关联后需重新下载。")
        _download("下载审核回执 JSON", report, "知危鉴_审核回执.json")
        st.caption("在知乎助手的「导出报告」中选择此回执，可检查哪些材料尚未关联。"
                   "回执只反映下载时的进度，不能用来恢复审核结果。")


def _audit(library, events):
    message = st.session_state.pop("case_notice", "")
    if message:
        st.success(message)
    st.caption("从知乎助手导出待审 JSON。每包最多 50 篇、2 MiB。导入前请移除敏感内容。"
               "上传的文件只用于本次会话，页面不会自动读取原文链接。")
    st.link_button("整理公开报道或使用知乎萃取助手 ↗",
                   "https://zhihu-disaster-case-extractor-kqojwnlr7fdrzhesgew7ma.streamlit.app/")
    upload = st.file_uploader("选择待审案例包", type=["json"], key="case_file",
                              max_upload_size=MAX_SIZE // (1024 * 1024))
    add = st.button("加入待审列表", disabled=upload is None)
    demo = False
    if upload is None:
        with st.expander("没有案例包？试用双来源示例"):
            st.caption("两份材料均为虚构的青禾社区暴雨演练。可先新建一条演练记录，"
                       "再把另一篇关联到同一记录。示例也需人工审核，可随时撤回或移除。")
            demo = st.button("加入两篇虚构练习材料")
    if demo or add:
        try:
            if not demo and upload.size > MAX_SIZE:
                raise ValueError("文件超过 2 MiB，请分批导出。")
            raw = Path(__file__).with_name("review_demo.json").read_bytes() if demo else upload.getvalue()
            count, batch = import_bundle(library, raw)
            st.session_state.last_case_batch = batch
            st.session_state.pop("receipt_all", None)
            st.success(f"新增 {count} 篇，内容完全相同的材料已跳过。")
        except ValueError as exc:
            st.error(str(exc))
    if not library:
        st.info("还没有待审材料。可到「案例检索」查阅编纂记录，或在「回放核对」中运行示例。")
        return
    pending = [key for key, item in library.items() if "target" not in item]
    done = [key for key in library if key not in pending]
    st.caption(f"待审 {len(pending)} 篇 · 已关联 {len(done)} 篇。离开前可在「保存与恢复」中保存审核版本。")
    _progress(library)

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
                st.session_state.case_notice = "已关联。可在「案例检索」中勾选「只看已关联审核材料的记录」核对并下载。"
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
                st.session_state.case_notice = "材料已退回待审，检索结果中已移除相应关联。"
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


def render_cases(workspace=False):
    library = st.session_state.setdefault("case_library", {})
    curated = load_events()
    if not workspace:
        st.session_state.pop("case_preview", None)
        events = collect_events(curated, library)
        st.title("案例检索")
        st.caption(f"全库编纂记录 {len(curated)} 条　·　本次会话新增 {len(events) - len(curated)} 条　·　"
                   "同一次灾害可能有多条记录。个人材料请在「材料工作台」审核和保存。")
        _timeline(events)
        return

    st.title("材料工作台")
    st.caption("本地导入、人工核对和版本管理。个人材料仅在本次会话中使用，离开前请主动保存。")
    mode = st.radio("案例工具", ["导入与审核", "保存与恢复", "回放核对"], horizontal=True)
    if mode == "保存与恢复":
        from case_vault import render_versions
        render_versions(library, curated)
        return
    st.session_state.pop("case_preview", None)
    if mode == "回放核对":
        _replay(curated)
    else:
        _audit(library, collect_events(curated, library))
