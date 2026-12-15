"""历史资料分析。时段端点均计入，同一条资料在每个相交的时段中各计一次。"""
from __future__ import annotations

from collections import Counter
from datetime import date
from html import escape

import altair as alt
import pandas as pd
import streamlit as st

from disaster_history import CATEGORIES, filter_events, history_events, load_events


_UNSPECIFIED = "未注明"


@st.cache_data(ttl=600, max_entries=4, scope="session", show_spinner="正在查询历史地震目录…")
def _with_quakes(period, compare_period, cats):
    """仅缓存成功的整组查询。单窗失败时由调用者统一退回编纂资料。"""
    return history_events(period, compare_period, categories=cats, merge_usgs=True)


def _controls():
    limits = dict(min_value=date(1900, 1, 1), max_value=date(2100, 12, 31))
    with st.expander("筛选日期、地区、灾种与对比时段"):
        start, end, types = st.columns([1, 1, 2])
        first = start.date_input("开始日期", date(2009, 1, 1), **limits)
        last = end.date_input("结束日期", date(2026, 12, 31), **limits)
        cats = types.multiselect("灾害大类", CATEGORIES, default=CATEGORIES)
        compare = st.toggle("对比另一时段")
        start, end, places = st.columns([1, 1, 2])
        earlier = start.date_input("对比开始日期", date(2015, 1, 1), disabled=not compare, **limits)
        later = end.date_input("对比结束日期", date(2019, 12, 31), disabled=not compare, **limits)
        options = sorted({row["province"] for row in load_events() if row.get("province")})
        regions = places.multiselect("来源标注地区", options + [_UNSPECIFIED], placeholder="全部地区")
        can_merge = "地质灾害" in cats and (not regions or _UNSPECIFIED in regions)
        usgs = st.toggle("补充 USGS 历史地震", disabled=not can_merge,
                         help="同一会话内，相同时段与类别的查询结果保留 10 分钟。")
        st.caption("含首尾两天。USGS 补充中国及周边 M≥5 地震，按 UTC 日期计入。"
                   "需选择地质灾害，地区保留全部或包含“未注明”。")
    return (first, last), (earlier, later) if compare else None, cats, regions, usgs and can_merge


def _timeline(rows, window):
    """保持完整日历轴。没有收录的时段显示 0，不跨过空年或空月。"""
    first, last = window
    months = (last.year - first.year) * 12 + last.month - first.month + 1
    if (last - first).days < 62:
        freq, size, unit = "D", 10, "日"
    elif months <= 24:
        freq, size, unit = "M", 7, "月"
    else:
        freq, size, unit = "Y", 4, "年"
    counts = Counter(row["date"][:size] for row in rows)
    periods = pd.period_range(first, last, freq=freq)
    dates = [str(t) for t in periods]
    ranges = [f"{max(first, t.start_time.date())} 至 {min(last, t.end_time.date())}" for t in periods]
    return unit, pd.DataFrame({"时间": dates, "记录数": [counts[t] for t in dates], "统计范围": ranges})


def _summary(rows, unit, timeline):
    if not rows:
        return "主时段内没有匹配的记录。"
    counts = Counter(row["category"] for row in rows)
    high = max(counts.values())
    leaders = [cat for cat in CATEGORIES if counts[cat] == high]
    if len(leaders) > 1:
        first = f"收录最多的 {len(leaders)} 类各有 {high} 条记录"
    elif len(counts) > 1:
        first = f"{leaders[0]}占比最高，共 {high} 条（{high / len(rows):.1%}）"
    else:
        first = f"主时段收录{leaders[0]} {high} 条"
    if len(timeline) == 1:
        return first + "。"
    peak = timeline["记录数"].max()
    dates = timeline.loc[timeline["记录数"] == peak, "时间"]
    label = {"年": "年份", "月": "月份", "日": "日期"}[unit]
    if len(dates) > 1:
        return f"{first}，有 {len(dates)} 个{label}并列最多，各收录 {peak} 条。"
    when = dates.iloc[0] + (" 年" if unit == "年" else "")
    return f"{first}，收录最集中的{label}为 {when}（{peak} 条）。"


def _time_chart(data, dark=False):
    text_color, grid = ("#DCECE6", "#3D5B5D") if dark else ("#435E60", "#DAE2DE")
    main, accent = ("#80C7B9", "#F69A74") if dark else ("#0D5554", "#C45530")
    labels = data["时间"].tolist()
    peak = int(data["记录数"].max())
    # 密集日期只标首尾与中间刻度，悬停时保留完整日期。
    n = min(len(labels), {4: 9, 7: 6, 10: 4}[len(labels[0])])
    ticks = [labels[round(i * (len(labels) - 1) / max(n - 1, 1))] for i in range(n)]
    base = alt.Chart(data).encode(
        x=alt.X("时间:O", sort=None, title=None,
                axis=alt.Axis(values=ticks, labelAngle=0, labelOverlap=True, tickSize=0, labelPadding=8)),
        y=alt.Y("记录数:Q", title=None, scale=alt.Scale(domain=[0, peak * 1.14]),
                axis=alt.Axis(tickMinStep=1, tickCount=5, domain=False, ticks=False)),
        tooltip=["统计范围:N", alt.Tooltip("记录数:Q", title="收录条数")])
    chart = base.mark_bar(cornerRadiusTopLeft=2, cornerRadiusTopRight=2).encode(
        color=alt.condition(alt.datum["记录数"] == peak, alt.value(accent), alt.value(main)))
    if len(data) <= 20 and peak < 100:
        chart += base.mark_text(dy=-9, color=text_color, fontSize=12).encode(text="记录数:Q")
    return (chart.properties(height=216, background="transparent")
            .configure_axis(labelColor=text_color, gridColor=grid, domainColor=grid, labelFontSize=12)
            .configure_view(stroke=None))


def _category_chart(cats, rows, other, dark=False):
    """直接标注条数和有符号差值，两个时段共用条形尺度。"""
    main = Counter(row["category"] for row in rows)
    second = Counter(row["category"] for row in other or [])
    max_count = max([1, *main.values(), *second.values()])

    def cell(n, color):
        return (f'<td><div class="zh-hist-bar"><i style="width:{100*n/max_count:.2f}%;'
                f'background:{color}"></i></div>{n}</td>')

    # 固定两列等宽，保证两个时段相同条数对应相同像素长度。
    columns = "<col><col>" if other is not None else "<col>"
    head = "<th>对比</th><th>差值</th>" if other is not None else "<th>占比</th>"
    parts = []
    for cat in sorted(cats, key=lambda c: -main[c]):
        a, b = main[cat], second[cat]
        line = f'<th scope="row">{escape(cat)}</th>' + cell(a, "#80C7B9" if dark else "#0D5554")
        if other is None:
            line += f"<td>{a / len(rows):.1%}</td>" if rows else "<td>—</td>"
        else:
            delta = f"{a - b:+d}" if a != b else "0"
            line += cell(b, "#F69A74" if dark else "#C45530") + f"<td>{delta}</td>"
        parts.append(f"<tr>{line}</tr>")
    mode = "zh-hist-dark" if dark else ""
    st.html("""
        <style>
        .zh-hist {width:100%;table-layout:fixed;border-collapse:collapse;color:#102F34;font-size:.9rem;
                  font-variant-numeric:tabular-nums;line-height:1.4}
        .zh-hist :is(th,td) {padding:.55rem .25rem;border:0;border-bottom:1px solid #d8e1db;
                           text-align:right;white-space:nowrap}
        .zh-hist th:first-child {text-align:left}
        .zh-hist thead th {color:#536965;font-weight:500;padding-top:0;font-size:.8rem}
        .zh-hist-bar {width:calc(100% - 2.4rem);min-width:1.2rem;height:.55rem;float:left;
                      background:#E6ECE8;margin-top:.3rem}
        .zh-hist-bar i {display:block;height:100%}
        .zh-hist-dark, .zh-hist-dark thead th {color:#DCECE6}
        .zh-hist-dark :is(th,td) {border-color:#3D5B5D}
        .zh-hist-dark .zh-hist-bar {background:#3D5B5D}
        </style>""" + f"""
        <table class="zh-hist {mode}" aria-label="各类收录条数">
        <colgroup><col style="width:5.1rem">{columns}<col style="width:3.5rem"></colgroup>
        <thead><tr><th>大类</th><th>主时段</th>{head}</tr></thead>
        <tbody>{''.join(parts)}</tbody></table>""")


def _comparison_note(main, other, window, comparison):
    first, last = window
    start, end = comparison
    delta = len(main) - len(other)
    diff = f"{delta:+d}" if delta else "0"
    text = f"主时段 {len(main)} 条，对比时段 {len(other)} 条，主时段减去对比时段为 {diff} 条。"
    if last - first != end - start:
        text += "两段时长不同，条数未按时长折算。"
    if first <= end and start <= last:
        text += "重叠日期的记录在两段中各计一次。"
    return text


@st.fragment
def _sources(main, period, other, compare_period, scope):
    label, rows = "主时段", main
    if compare_period and st.radio("查看时段", [label, "对比时段"], horizontal=True) == "对比时段":
        label, rows, period = "对比时段", other, compare_period
    if not rows:
        st.caption(f"{label}没有匹配的记录。")
        return
    source = pd.DataFrame([{
        "日期": row["date"], "事件": row["name"], "大类": row["category"], "子类": row["subtype"],
        "标注地区": row.get("province") or "未注明", "来源": row.get("source") or "未注明",
        "来源链接": row.get("source_url") or None, "记录编号": row["id"], "记录分级": row.get("severity")
    } for row in sorted(rows, key=lambda r: r["date"], reverse=True)])
    st.caption(f"{label} {len(rows)} 条，其中 {source['来源链接'].count()} 条附链接。"
               "部分链接指向机构栏目或转载页面，请按日期与名称核查原文。")
    st.dataframe(source, width="stretch", hide_index=True,
                 column_config={"来源链接": st.column_config.LinkColumn(display_text="查阅")})
    export = source.assign(时段起日=period[0], 时段止日=period[1], 筛选口径=scope)
    st.download_button(f"下载{label}记录与来源", export.to_csv(index=False).encode("utf-8-sig"),
                       file_name=f"历史记录_{label}_{period[0]}_{period[1]}.csv",
                       mime="text/csv", on_click="ignore")


def tab_academic():
    st.title("历史灾害统计")
    dark = st.session_state.get("dark_mode", False)
    window, comparison, cats, regions, use_usgs = _controls()
    if None in window or (comparison and None in comparison):
        st.info("请补齐所选时段的日期。")
        return
    if window[0] > window[1] or (comparison and comparison[0] > comparison[1]):
        st.warning("起始日期不能晚于结束日期，请检查时间窗。")
        return
    if not cats:
        st.info("请选择至少一个灾害大类。")
        return

    period = tuple(map(str, window))
    compare_period = tuple(map(str, comparison)) if comparison else None
    try:
        all_events = (_with_quakes(period, compare_period, cats) if use_usgs else
                      history_events(period, compare_period, categories=cats))
    except ConnectionError:
        st.warning("USGS 历史地震目录暂不可用，本次所有时间窗均仅统计编纂事件。")
        all_events = history_events(period, compare_period, categories=cats)
        use_usgs = False

    if regions:
        # 筛选原始地区字段，地图中的空间归省不会影响记录清单和筛选结果。
        all_events = [r for r in all_events if (r.get("province") or _UNSPECIFIED) in regions]
    rows = filter_events(all_events, *period)
    other = filter_events(all_events, *compare_period) if comparison else None
    unit, timeline = _timeline(rows, window)
    tag = "全部五类" if len(cats) == len(CATEGORIES) else "、".join(cats)
    dates = f"{window[0]} 至 {window[1]}"
    if comparison:
        dates += f"　对比 {comparison[0]} 至 {comparison[1]}"
    area = "、".join(regions) or "全部地区"
    scope = f"{area}　·　{tag}　·　{'编纂资料与 USGS' if use_usgs else '编纂资料'}"
    st.caption(f"{dates}　·　{scope}")
    st.subheader("资料集中在哪些时段和灾种？")
    st.write(_summary(rows, unit, timeline))
    k1, k2, k3 = st.columns(3)
    k1.metric("主时段记录数", len(rows))
    k2.metric("已注明省份数", len({r["province"] for r in rows if r.get("province")}))
    k3.metric("涉及大类数", len({r["category"] for r in rows}))
    if comparison:
        st.write(_comparison_note(rows, other, window, comparison))
    if rows or other:
        when, what = st.columns([1.4, 1], gap="large") if rows and len(timeline) > 1 else (None, st.container())
        if when is not None:
            with when:
                st.markdown(f"**主时段每{unit}收录条数**")
                st.altair_chart(_time_chart(timeline, dark), width="stretch", theme=None)
        with what:
            st.markdown("**各类收录条数**")
            _category_chart(cats, rows, other, dark)
    st.caption("每条资料计一次。同一事件可能有多条记录，空档只表示未收录，不能据此推算灾害发生频率或风险。")
    if use_usgs:
        usgs_n = sum(r["id"].startswith("usgs-") for r in rows)
        st.caption(f"主时段含编纂资料 {len(rows)-usgs_n} 条、USGS 地震 {usgs_n} 条。两种来源分别计数，未跨来源去重。")

    with st.expander("核查来源与下载记录明细"):
        _sources(rows, period, other, compare_period, scope)
    if not all_events:
        return
    try:
        from viz_academic import render_academic_figures
    except ImportError:
        st.warning("地图与原图需要 Matplotlib。仍可查阅上方统计和来源。")
        return
    render_academic_figures(all_events, period=period, compare_period=compare_period, scope=scope)
