"""Desktop event watch. The editorial view never waits on a remote image."""
import csv
import io
from html import escape
from pathlib import Path

import streamlit as st

from watch_feeds import matching_reports, matches_quake, read_channels
from watch_brief import render_brief
from watch_export import FOLLOW, NOTES, source_csv, sources, watchlist
from watch_sources import (AERIAL, EXTRACTOR, FEEDS, GALLERY, OBS, REPORTS, UPDATES, USGS,
                           editorial_rows, search_links)
from zhengzhou_report import REPORT

HERE = Path(__file__).parent
OPTIONS = ("生成专题", "会宁地震", "通报与报道", "查其他事件", "调查报告")


def _link(url, label, cls=""):
    return (f'<a href="{escape(url, quote=True)}" target="_blank" rel="noopener noreferrer" '
            f'class="{cls}">{escape(label)} <span aria-hidden="true">↗</span></a>')


def _block(content):
    st.html(f'<div class="watch">{content}</div>')


def event_header(photo):
    current = search_links("甘肃 会宁 地震")
    return f"""
    <article class="w-hero">
      <div class="w-text">
        <div class="w-meta">甘肃省　/　白银市　/　会宁县</div>
        <h2>甘肃会宁 5.8 级地震</h2>
        <div class="w-time">2026 年 12 月 14 日　05:13　北京时间</div>
        <div class="w-facts">
          <div><span>北纬</span>35.79°</div><div><span>东经</span>105.38°</div>
          <div><span>震源深度</span>10 <small>千米</small></div>
        </div>
        <p>{_link(OBS, '中国地震台网测定 · 新华社发布')}<br>
        同一次地震，{_link(USGS + 'origin/detail', 'USGS')} 记录为 Mww 5.4，位置为 35.844°N、105.368°E。</p>
        <div class="w-actions">
          {_link(GALLERY, '新华社现场图集', 'w-cta')}
          {_link(AERIAL, '安置点航拍')}
          {_link(current['查新闻'], '搜最新报道')}
          {_link(current['找图片'], '搜现场图片')}
        </div>
      </div>
      <figure>
        <details class="w-map">
          <summary>
            <img src="{escape(photo, quote=True)}" alt="会宁地震 USGS ShakeMap 第五版，星号为震中，底部颜色表示估计烈度"/>
            <span class="w-in">放大图件　⤢</span><span class="w-out">收起图件　×</span>
          </summary>
        </details>
        <figcaption>{_link(USGS + 'shakemap/intensity', 'USGS · ShakeMap v5')}
        <br>估计烈度 MMI，含完整图例<br>图上时刻为 UTC，震级采用 USGS 口径</figcaption>
      </figure>
    </article>"""


def event_digest():
    cards = []
    for pub, kind, title, desk, summary, url in UPDATES:
        cards.append(f"""<article class="w-card">
          <header><b>{escape(kind)}</b>{escape(desk)}<time>{escape(pub)}</time></header>
          <h3>{_link(url, title)}</h3>
          <p>{escape(summary)}</p>
        </article>""")
    date = max(row[0][:10] for row in UPDATES)
    year, month, day = map(int, date.split("-"))
    return f"""
        <div class="w-top"><h2>当地情况</h2><span>摘编至 {year} 年 {month} 月 {day} 日　·　按发布时间排列</span>
        {_link(EXTRACTOR+'huining', '对读报道与救援通报')}</div>
        <div class="w-cards">{''.join(cards)}</div>
    """


def source_status(key, snap):
    origin, url = FEEDS[key]
    if snap.failed:
        info = "本次未连通或网页结构已变化"
        if snap.rows:
            info += f" · 保留 {snap.fetched} 的结果"
    else:
        info = f"读取于 {snap.fetched} · 识别 {len(snap.rows)} 条"
    return f'<div class="w-source">{_link(url, origin)}<span>{info}</span></div>'


def _entries(rows, labels=None):
    content = []
    for date, title, url in rows:
        meta = ""
        if labels is not None:
            agency, basis, _, status = labels[url]
            meta = f"<small>{escape(agency)} · {basis} · {status}</small>"
            if url in NOTES:
                _, kind, heading, _, summary = NOTES[url]
                meta += (f'<p class="w-note"><b>{escape(kind)}　{escape(heading)}</b>'
                         f'{escape(summary)}</p>')
        content.append(f'<div><time>{escape(date)}</time><div>{_link(url, title)}{meta}</div></div>')
    return '<div class="w-list">' + "".join(content) + '</div>'


def _save_sources(rows, labels, focus=False):
    name = "会宁地震跟踪" if focus else "检索结果"
    st.download_button(f"下载 {len(rows)} 条{name}出处 CSV", source_csv(rows, labels),
                       file_name=f"知危鉴-{name}出处.csv", mime="text/csv", on_click="ignore",
                       key="follow_sources" if focus else "search_sources",
                       icon=":material/download:")


@st.fragment(run_every=600)
def _latest():
    left, right = st.columns([4, 1], vertical_alignment="center")
    left.subheader("会宁地震 · 通报与本地报道")
    refresh = right.button("刷新栏目", key="watch_now", icon=":material/refresh:", width="stretch")
    st.caption("页面打开时每 10 分钟检查两个部门栏目和一个地方新闻首页。手动刷新间隔 30 秒。按标题匹配，原文需自行核对。")
    with st.spinner("正在核对公开栏目…"):
        updates = read_channels(FOLLOW, refresh)
    links = [("新华社现场图集", GALLERY), ("安置点航拍", AERIAL), ("核对震中数据", OBS),
             ("查更多报道", search_links("会宁 地震")["查新闻"])]
    _block('<div class="w-actions">' + "".join(_link(url, title) for title, url in links) + '</div>')
    saved = watchlist(updates)
    with st.container(horizontal=True, vertical_alignment="center"):
        st.download_button("下载跟踪简报", lambda: render_brief(updates),
                           file_name="知危鉴-会宁地震跟踪简报.html", mime="text/html",
                           key="follow_brief", icon=":material/article:", on_click="ignore",
                           help="单个 HTML 文件，可离线搜索摘编和标题、筛选图集与视频、打印所选资料。")
        _save_sources(saved, sources(updates), focus=True)
    st.caption("简报和 CSV 合并栏目标题与本站摘编，同一原文只收一次。简报可离线筛选图集和视频，点标题联网看原文。")
    for key, snap in updates.items():
        _block(source_status(key, snap))
        rows = [(item.published, item.title, item.url) for item in snap.rows if matches_quake(item)]
        if not snap.failed:
            marker = "seen_public_" + key
            urls = {row[-1] for row in rows}
            fresh = urls - st.session_state.get(marker, urls)
            st.session_state[marker] = urls
            if fresh:
                st.caption(f"与本次会话上次成功查询相比，新增 {len(fresh)} 条标题。")
                rows = sorted(rows, key=lambda row: row[-1] not in fresh)
        if rows:
            _block(_entries(rows[:6]))
            if len(rows) > 6:
                with st.expander(f"再看 {len(rows)-6} 条 · {FEEDS[key][0]}"):
                    _block(_entries(rows[6:]))
        elif not snap.failed:
            st.caption("本次读取的栏目首页中未匹配到会宁及周边地震标题。")
    st.caption("中新网甘肃的日期取自文章链接。未标年份的月日按原栏目保留。请打开原文核对发布时间、拍摄地点与统计范围。")


def _set_query(value):
    st.session_state.watch_query = value


def _prepare_topic(terms):
    st.session_state.topic_request = {"name": terms, "local": True}
    st.session_state.watch_entry = "生成专题"


@st.fragment(run_every=600)
def _find_event():
    st.subheader("按地区和灾种追踪")
    st.caption("多个词用空格分隔。先查公开栏目标题和本站摘编，点击站外入口才会把检索词交给搜索引擎。请只输入公开事件。")
    terms = st.text_input("检索词", placeholder="如　渭南 地震　或　郑州 暴雨", max_chars=90,
                          label_visibility="collapsed", key="watch_query")
    with st.container(horizontal=True):
        for label in ("会宁 地震", "柳家岔村 航拍", "西吉 地震", "渭南 地震", "郑州 暴雨", "积石山 地震"):
            st.button(label, on_click=_set_query, args=(label,), key="quick_"+label)
    if not terms.strip():
        return
    st.button("带入专题，整理本站资料", on_click=_prepare_topic, args=(terms,), key="build_from_sources")
    links = search_links(terms)
    _block('<div class="w-actions">' + "".join(_link(link, title, "w-cta" if i == 0 else "")
           for i, (title, link) in enumerate(links.items())) + '</div>')
    st.caption("站外结果可能包含旧闻、转发或异地图片。请核对报道日期、拍摄地和原始署名。")
    tools, detail = st.columns([1, 3], vertical_alignment="center")
    refresh = tools.button("重新检查栏目", key="search_now", icon=":material/refresh:")
    with st.spinner("正在读取公开栏目…"):
        updates = read_channels(FEEDS, refresh)
    successes = sum(not snap.failed for snap in updates.values())
    retained = sum(bool(snap.failed and snap.rows) for snap in updates.values())
    status = f"本次可用栏目 {successes} / {len(updates)}"
    if retained:
        status += f"　·　另有 {retained} 个栏目保留上次结果"
    with detail.expander(status + "　·　查看来源和读取时间"):
        for key, snap in updates.items():
            _block(source_status(key, snap))
    result = [(item.published, item.title, item.url) for snap in updates.values() for item in snap.rows]
    stories, context = editorial_rows()
    result = list(matching_reports(result + list(REPORTS) + stories, terms, context))
    if result:
        labels = sources(updates)
        heading, export = st.columns([3, 2], vertical_alignment="center")
        heading.subheader(f"找到 {len(result)} 条资料")
        with export:
            _save_sources(result, labels)
        _block(_entries(result, labels))
    else:
        st.info("在可用的栏目首页和摘编中未匹配到资料。可调整关键词或用上方入口查找报道与影像。")
    st.caption("每 10 分钟检查一次栏目。离开本页后停止检查。不向读者发送通知。")


def _open_zhengzhou(section):
    st.session_state.next_module = "研究首页"
    st.session_state.read_key = "zhengzhou-2021"
    st.session_state.reader_location = {"section": section}


def report_csv(rows):
    data = io.StringIO(newline="")
    writer = csv.writer(data)
    writer.writerow(["发布日期", "报告题名", "应急管理部原文"])
    for date, title, url in rows:
        safe = "'" + title if title.lstrip().startswith(("=", "+", "-", "@")) else title
        writer.writerow([date, safe, url])
    return data.getvalue().encode("utf-8-sig")


def _reports():
    st.subheader("事故与灾害调查报告")
    st.caption("依据应急管理部公开目录与四篇精选资料整理。使用发布日期，标题中的日期通常是事发时间。")
    with st.container(horizontal=True):
        st.button("研读郑州 7·20", icon=":material/article:", on_click=_open_zhengzhou, args=("timeline",))
        st.button("看当时影像", icon=":material/photo_library:", on_click=_open_zhengzhou, args=("photos",))
        st.link_button("调查报告 PDF", REPORT["source"])
        st.link_button("查看完整目录", FEEDS["reports"][1])
    left, right = st.columns([4, 1], vertical_alignment="bottom")
    terms = left.text_input("按地点、事故类型或发布年份筛选", key="report_terms", max_chars=90,
                            placeholder="如　郑州　·　火灾　·　长沙 4·29")
    refresh = right.button("更新目录", key="reports_now", icon=":material/refresh:", width="stretch")
    with st.spinner("查询应急管理部目录…"):
        snap = read_channels(("reports",), refresh)["reports"]
    _block(source_status("reports", snap))
    rows = [(r.published, r.title, r.url) for r in snap.rows] + list(REPORTS)
    selected = sorted(matching_reports(rows, terms), reverse=True)
    if selected:
        _block(_entries(selected))
        st.download_button(f"下载 {len(selected)} 条报告出处 CSV", data=report_csv(selected),
                           file_name="知危鉴-调查报告出处.csv", mime="text/csv", on_click="ignore")
    else:
        st.info("当前目录没有匹配标题，可用其他地名、年份或事故类型，或打开应急管理部目录查阅。")
    if terms.strip():
        st.link_button("在政府网站查找相关报告", search_links(terms)["找调查报告"])


def watch(dark=False):
    style = (HERE / "watch.css").read_text(encoding="utf-8")
    if dark:
        style += """
        [data-testid=stMain] .watch {
          --paper:#193338; --ink:#f3f3e9; --body:#d6e4df; --muted:#b4cbc4; --rule:#3a5458;
          --active:#8fd8c8; --accent:#ffc088;
        }
        .st-key-watch_view [role=radiogroup] label:has(input:checked) p {color:#ffc088}
        """
    st.html(f"<style>{style}</style>")
    st.title("事件跟踪")
    if name := st.session_state.pop("watch_entry", None):
        st.session_state.watch_view = name
    elif "watch_view" not in st.session_state:
        st.session_state.watch_view = "会宁地震"
    if query := st.session_state.pop("watch_prefill", None):
        st.session_state.watch_query = query
    section = st.radio("事件跟踪视图", OPTIONS, key="watch_view", horizontal=True,
                       label_visibility="collapsed")
    if section == "生成专题":
        from topic_ui import show_builder
        show_builder(dark)
    elif section == "通报与报道":
        _latest()
        with st.expander("查看有明确统计时点的摘编"):
            _block(event_digest())
    elif section == "查其他事件":
        _find_event()
    elif section == "调查报告":
        _reports()
    else:
        from reader import _asset
        _block(event_header(_asset("huining-usgs-v5.jpg")))
        _block(event_digest())
        _latest()
