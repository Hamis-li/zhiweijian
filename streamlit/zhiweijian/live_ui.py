"""地震目录与历史气旋图层。筛选、统计、下载使用同一批记录。"""
from __future__ import annotations

import csv
import io
import json
import math
from collections import Counter
from html import escape

import streamlit as st

import data_online as source
import quake_archive as archive


REGIONS = {
    "全球": None, "中国及周边": (73, 18, 135, 54), "东部沿海及周边": (110, 18, 125, 32),
    "日本及周边": (128, 30, 146, 46), "东南亚及周边": (95, 5, 125, 25),
}
WINDOWS = {"近七日目录": None, "近 72 小时": 72, "近 24 小时": 24, "近 1 小时": 1}
STATUS = {"reviewed": "人工复核", "automatic": "自动发布"}
SOURCES = ("[USGS 周报原始数据](" + source.USGS_FEED + ")　·　"
           "[字段说明](https://earthquake.usgs.gov/data/comcat/data-eventterms.php)")
TERRA, PINE = "#C45530", "#0D5554"
PAGE_SIZE = 500


def _archive_mode(prefix):
    # Keep the visitor's choice across the two pages, never change sources on failure.
    mode = st.toggle("查阅本地历史样本　·　2000—2026 年",
                     value=st.session_state.get("quake_archive_mode", False), key=prefix + "_archive")
    st.session_state["quake_archive_mode"] = mode
    if not mode:
        st.caption("当前使用 USGS 在线周报，时间按 UTC 筛选。切换到历史样本可离线查阅泸定等地震。")
    return mode


def _archive_filters(prefix, dataset):
    info = dataset["archive"]
    st.caption(f"USGS 历史样本　·　{info['first']} 至 {info['last']}（UTC）　·　"
               f"东经 70°–140°，北纬 15°–55°　·　M≥4.5　·　{dataset['count']:,} 条。"
               "2026 年仅收录部分月份。本页不查询实时数据。")
    regions = [name + "附近" for name in archive.EXAMPLES] + ["样本全范围", "自定义经纬度"]
    saved = st.session_state.get("quake_archive_filters", {})
    prefix += "_hist"
    region, year, mag, keyword = st.columns([1, 1, 1.15, 1.5], gap="medium")
    place = region.selectbox("历史范围", regions, index=regions.index(saved.get("region", regions[0])),
                             key=prefix + "_place")
    same = saved.get("region") == place
    default, bounds, _ = archive.EXAMPLES.get(place.removesuffix("附近"), (None, archive.BOUNDS, None))
    years = [None, *range(int(info["last"][:4]), int(info["first"][:4]) - 1, -1)]
    initial = saved.get("year") if same else default
    selected = year.selectbox("年份（UTC）", years,
                              index=years.index(initial) if initial in years else 0,
                              format_func=lambda y: str(y) if y else "全部年份", key=prefix + "_year_" + place)
    minimum = mag.slider("最低震级", archive.MIN_MAG, 10.0, saved.get("min_mag", archive.MIN_MAG),
                         0.5, key=prefix + "_mag")
    query = keyword.text_input("地点或事件编号", value=saved.get("query", ""), placeholder="地名原文或 USGS 编号",
                               max_chars=160, key=prefix + "_query").strip()
    if place == "自定义经纬度":
        w, s, e, n = saved["bounds_wsen"] if same else archive.BOUNDS
        west, east, south, north = st.columns(4)
        w = west.number_input("西界经度", 70.0, 140.0, float(w), key=prefix + "_west")
        e = east.number_input("东界经度", 70.0, 140.0, float(e), key=prefix + "_east")
        s = south.number_input("南界纬度", 15.0, 55.0, float(s), key=prefix + "_south")
        n = north.number_input("北界纬度", 15.0, 55.0, float(n), key=prefix + "_north")
        if s >= n or w >= e:
            st.warning("请让北界高于南界、东界大于西界。")
            return None
        bounds = w, s, e, n
    w, s, e, n = bounds
    st.caption(f"当前范围　东经 {w:g}°–{e:g}°，北纬 {s:g}°–{n:g}°。"
               "按矩形边界检索，范围内的地震未必属于同一震序。")
    filters = {"region": place, "bounds_wsen": bounds, "hours": None,
               "year": selected, "min_mag": minimum, "query": query}
    st.session_state["quake_archive_filters"] = filters
    return filters


def _archive_view(prefix):
    try:
        dataset = archive.load_archive()
    except (OSError, ValueError):
        st.warning("本地 USGS 历史样本暂时无法读取。请重试，或手动切换到在线周报。")
        st.button("重新读取历史样本", key=prefix + "_archive_retry")
        return None, None
    return dataset, _archive_filters(prefix, dataset)


def _filters(prefix):
    region, window, mag, keyword = st.columns([1, 1, 1.15, 1.5], gap="medium")
    place = region.selectbox("空间范围", [*REGIONS, "自定义经纬度"], key=prefix + "_place")
    period = window.selectbox("统计时段", list(WINDOWS), key=prefix + "_period")
    minimum = mag.slider("最低震级", -2.0, 10.0, 4.5, 0.5, key=prefix + "_mag")
    query = keyword.text_input("地点、台网或事件编号", placeholder="输入地名原文或编号",
                               max_chars=160, key=prefix + "_query").strip()
    bounds = REGIONS.get(place)
    if place == "自定义经纬度":
        west, east, south, north = st.columns(4)
        w = west.number_input("西界经度", -180.0, 180.0, 73.0, key=prefix + "_west")
        e = east.number_input("东界经度", -180.0, 180.0, 135.0, key=prefix + "_east")
        s = south.number_input("南界纬度", -90.0, 90.0, 18.0, key=prefix + "_south")
        n = north.number_input("北界纬度", -90.0, 90.0, 54.0, key=prefix + "_north")
        if s >= n or w == e or (w, e) == (180, -180):
            st.warning("请让北界高于南界，并给出不同的东西边界。西界大于东界时跨越 180° 经线。")
            return None
        bounds = (w, s, e, n)
    if bounds:
        w, s, e, n = bounds
        note = "，跨越 180° 经线" if w > e else ""
        st.caption(f"经度 {w:g}° 至 {e:g}°{note}，纬度 {s:g}° 至 {n:g}°。"
                   "按矩形范围筛选，含边界。东经、北纬取正值。")
    return {"region": place, "bounds_wsen": bounds, "hours": WINDOWS[period],
            "min_mag": minimum, "query": query}


def _select(dataset, filters):
    end = dataset["generated_ms"] or dataset["fetched_ms"]
    hours, bounds = filters["hours"], filters["bounds_wsen"]
    words = filters["query"].casefold().split()
    rows = []
    for event in dataset["earthquakes"]:
        if event["magnitude"] < filters["min_mag"]:
            continue
        if filters.get("year") and int(event["date"][:4]) != filters["year"]:
            continue
        if hours and not end - hours * 3_600_000 <= event["time_ms"] <= end:
            continue
        if bounds:
            west, south, east, north = bounds
            lon, lat = event["lon"], event["lat"]
            inside = west <= lon <= east if west < east else lon >= west or lon <= east
            if not inside or not south <= lat <= north:
                continue
        if words:
            text = " ".join(event[k] for k in ("id", "title", "network", "desc", "region")).casefold()
            if not all(w in text for w in words):
                continue
        rows.append(event)
    return rows


def _beijing(event):
    text = source.utc_text(event["time_ms"] + 8 * 3_600_000)
    if text:
        return text[:16 if event.get("precision") == "minute" else 19]


def _columns(event):
    return {
        "发震时间（UTC）": event["date"], "北京时间（UTC+8）": _beijing(event), "震级": event["magnitude"],
        "震级类型": event["mag_type"], "震源深度（千米）": event["depth_km"],
        "地点原文": event["region"], "台网": event["network"],
        "复核情况": STATUS.get(event["status"], "未标明"), "事件编号": event["id"],
        "经度": event["lon"], "纬度": event["lat"], "目录类型": event["category"],
        "记录更新（UTC）": event["updated"], "事件页": event["source_url"] or None,
    }


def _csv_value(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def _csv(rows, dataset):
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    for i, event in enumerate(rows):
        record = _columns(event)
        if dataset.get("archive"):
            record.update({"来源": "USGS 历史样本", "样本文件": dataset["archive"]["filename"],
                           "时间精度": "分钟", "目录链接": dataset["source"]})
        else:
            record.update({"发震时刻（毫秒时间戳）": event["time_ms"], "目录生成": dataset["generated_at"],
                           "资料获取": dataset["fetched_at"], "来源": source.USGS_FEED})
            if "reported" in dataset["quality"]:
                record.update({"周报标注条数": dataset["quality"]["reported"],
                               "实际接收条数": dataset["quality"]["total"]})
        if not i:
            writer.writerow(record.keys())
        writer.writerow(map(_csv_value, record.values()))
    return output.getvalue().encode("utf-8-sig")


def _geojson(rows, dataset, filters):
    # GeoJSON elevation is not depth below the reference surface. Keep depth in properties.
    features = [{
        "type": "Feature", "id": row["id"],
        "geometry": {"type": "Point", "coordinates": [row["lon"], row["lat"]]},
        "properties": {k: v for k, v in row.items() if k not in ("lon", "lat")},
    } for row in rows]
    metadata = {"source": dataset.get("source", source.USGS_FEED), "filters": filters, "count": len(rows)}
    metadata.update({k: dataset[k] for k in ("generated_ms", "fetched_ms", "quality")})
    if dataset.get("archive"):
        metadata["archive"] = dataset["archive"]
    return json.dumps({"type": "FeatureCollection", "metadata": metadata, "features": features},
                      ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()


def _downloads(rows, dataset, filters):
    name = "USGS_历史样本" if dataset.get("archive") else "地震目录"
    with st.container(horizontal=True):
        st.download_button("下载地震表格", lambda: _csv(rows, dataset), name + ".csv",
                           "text/csv", on_click="ignore")
        st.download_button("下载地震点位", lambda: _geojson(rows, dataset, filters), name + ".geojson",
                           "application/geo+json", on_click="ignore")
    st.caption(f"CSV 和 GeoJSON 包含全部 {len(rows):,} 条匹配记录。点位文件另附筛选条件与来源信息。")


def _origin(dataset, filters):
    quality = dataset["quality"]
    if dataset.get("archive"):
        if quality["invalid"] or quality["duplicate"]:
            st.warning(f"已跳过 {quality['invalid']} 条异常记录，按编号去重 {quality['duplicate']} 条。")
        return
    if "reported" in quality:
        count = quality["reported"]
        label = f"标注 {count:,} 条" if count is not None else "记录数标注异常"
        st.warning(f"USGS 周报{label}，实际收到 {quality['total']:,} 条。"
                   "以下结果仅统计已收到的有效记录，目录可能不完整。")
    elif not quality["total"]:
        st.warning("USGS 周报返回空目录。暂时无法据此判断是否发生地震。")
    if quality["invalid"]:
        st.caption(f"有 {quality['invalid']:,} 条记录缺少必要字段或格式异常，已跳过。")
    if "reported" in quality or not quality["total"] or quality["invalid"]:
        st.button("重新读取周报", key="partial_week_retry")
    generated = dataset["generated_at"]
    anchor = dataset["generated_ms"] or dataset["fetched_ms"]
    hours = filters["hours"]
    if hours:
        interval = f"{source.utc_text(anchor - hours * 3_600_000)} 至 {source.utc_text(anchor)}"
    else:
        interval = "USGS 近七日目录"
    st.caption(f"{interval}　·　目录生成 {generated or '未提供'}　·　获取 {dataset['fetched_at']}")
    if not generated and hours:
        st.caption("目录未提供生成时间，以上时段按获取时间倒推。")
    if generated and abs(dataset["fetched_ms"] - anchor) > 3_600_000:
        st.info("目录生成时间与获取时间相差超过一小时，请核对来源时间后再使用。")


def _sources(dataset):
    q = dataset["quality"]
    with st.expander("来源与统计口径"):
        if dataset.get("archive"):
            st.markdown(f"[USGS 地震目录]({archive.CATALOG})　·　{dataset['archive']['filename']}")
            st.write("历史文件保留发震时间至分钟。时间与年份筛选以 UTC 为准，北京时间为 UTC+8。"
                     "事件链接依据 USGS 编号生成，原站参数可能已修订。未收录的深度、震级类型与复核情况留空。")
            st.caption("地名沿用原文。泸定、汶川和积石山为便于检索添加的震例名称。"
                       "样本有地区、时间和震级限制，不能代表全部地震。")
            return
        st.markdown(SOURCES)
        st.write(f"原始目录 {q['total']} 条。排除其他类型 {q['other']} 条、撤回 {q['deleted']} 条、"
                 f"格式异常或必需字段缺失 {q['invalid']} 条，按事件编号合并重复 {q['duplicate']} 条。")
        st.caption("短时段以目录生成时刻为终点，含首尾边界。完整目录缓存 10 分钟，地震参数可能修订。"
                   "地名和台网代码沿用原文。各地监测覆盖不同，记录数不能直接表示当地风险。")


def report_query(event):
    """Map only verified IDs to Chinese names. Other events retain their USGS place."""
    from watch_sources import event_search
    known = {"us7000u61t": "甘肃会宁", "us7000i59t": "四川泸定",
             "us7000ljvg": "甘肃积石山", "usp000g650": "四川汶川"}
    name = known.get(event["id"])
    if name:
        return event_search(name + " 地震", (_beijing(event) or event["date"])[:10])
    if not event.get("region"):
        return None
    return f"{event['region']} earthquake {event['date'][:10]}"


def _record(rows, prefix):
    by_id = {e["id"]: e for e in rows}

    def label(ref):
        e = by_id[ref]
        return f"{e['date'][:16]} · M{e['magnitude']} · {ref}"

    ref = st.selectbox("查阅事件原始记录", list(by_id), format_func=label, key=prefix + "_event")
    selected = by_id[ref]
    depth = selected["depth_km"]
    historical = selected.get("precision") == "minute"
    if historical and selected["desc"]:
        st.markdown(f"**{selected['desc']}地震**　·　USGS 历史样本")
    st.text(selected["region"] or "原目录未注明地点")
    st.write(f"**M{selected['magnitude']}**　·　{selected['date']}")
    if _beijing(selected):
        st.caption(f"北京时间（UTC+8）　{_beijing(selected)}")
    coords = f"经度 {selected['lon']}°　纬度 {selected['lat']}°"
    if historical:
        st.caption(coords)
        st.text(f"编号 {ref}")
        st.caption("样本时间精确到分钟。震源深度、震级类型和历次修订可到事件页核对。")
    else:
        st.caption(coords + (f"　深度 {depth} 千米" if depth is not None else "　深度未提供"))
        st.text(f"编号 {ref}　台网 {selected['network'] or '未标明'}　震级类型 {selected['mag_type'] or '未标明'}")
        st.caption(f"{STATUS.get(selected['status'], '复核状态未标明')}　·　记录更新 {selected['updated'] or '未提供'}")
    if selected["source_url"]:
        st.link_button("查阅 USGS 事件页", selected["source_url"])
    else:
        st.caption("目录未提供与编号相符的事件链接，请按编号核对原始目录。")
    if query := report_query(selected):
        from watch_sources import APP, search_links
        links = search_links(query)
        with st.container(horizontal=True):
            if ref == "us7000u61t":
                st.link_button("会宁震情跟踪", APP + "?story=huining-2026")
            if ref in {"us7000i59t", "us7000ljvg"}:
                book = "luding-2022" if ref == "us7000i59t" else "jishishan-2023"
                st.link_button("专题影像", APP + "?case=" + book + "&section=photos")
            for label in ("查新闻", "找图片", "查政府通报"):
                st.link_button(label, links[label])
        st.caption("新闻、图片和政府通报为站外检索，请核对资料日期和地点。")
    return selected


def _time_counts(rows, dataset, hours):
    # Fixed UTC buckets keep labels comparable across locations and refreshes.
    if dataset.get("archive"):
        one_year = len({e["date"][:4] for e in rows}) == 1
        counts = Counter(e["date"][:7 if one_year else 4] for e in rows)
        return dict(sorted(counts.items())), "每月" if one_year else "每年"
    minutes, title = {None: (1440, "每日"), 72: (360, "每 6 小时"),
                      24: (120, "每 2 小时"), 1: (5, "每 5 分钟")}[hours]
    step = minutes * 60_000
    counts = Counter(e["time_ms"] // step for e in rows)
    end = dataset["generated_ms"] or dataset["fetched_ms"]
    start = end - (hours or 168) * 3_600_000
    if min(counts) >= start // step and max(counts) <= end // step:
        for bucket in range(start // step, end // step + 1):
            counts.setdefault(bucket, 0)
    return {source.utc_text(k * step)[5:16 if hours else 10]: counts[k] for k in sorted(counts)}, title


def _chart(rows, dataset, filters, page):
    import altair as alt
    import pandas as pd

    dark = st.session_state.get("dark_mode")
    ink, grid = ("#D2E1DE", "#3B5C5A") if dark else ("#455E5D", "#DCE3DD")
    pine, terra = ("#67B9AD", "#F0926D") if dark else (PINE, TERRA)
    mode = st.radio("分布视图", ["发震时段", "震级区间", "震中坐标"], horizontal=True,
                    label_visibility="collapsed")
    if mode == "震中坐标":
        frame = pd.DataFrame([_columns(e) for e in page])
        x_min, y_min, x_max, y_max = filters.get("bounds_wsen") or (-180, -90, 180, 90)
        if x_min > x_max:
            x_min, x_max = -180, 180
        chart = alt.Chart(frame).mark_circle(color=pine, opacity=.65).encode(
            x=alt.X("经度:Q", scale=alt.Scale(domain=[x_min, x_max])),
            y=alt.Y("纬度:Q", scale=alt.Scale(domain=[y_min, y_max])),
            size=alt.Size("震级:Q", scale=alt.Scale(zero=False, range=[16, 170]), legend=None),
            tooltip=["发震时间（UTC）:N", "地点原文:N", "震级:Q", "事件编号:N"])
    else:
        if mode == "发震时段":
            counts, unit = _time_counts(rows, dataset, filters["hours"])
            values = list(counts.items())
        else:
            counts = Counter(math.floor(e["magnitude"]) for e in rows)
            values = [(f"{max(m, filters['min_mag']):g} 至 {m + 1}", counts[m]) for m in sorted(counts)]
        data = pd.DataFrame(values, columns=[mode, "记录数"])
        chart = alt.Chart(data).mark_bar(size=max(8, min(40, 420 // len(values))),
                                         cornerRadiusTopLeft=2, cornerRadiusTopRight=2).encode(
            x=alt.X(mode + ":O", title=None, sort=None, axis=alt.Axis(labelAngle=-45 if len(values) > 8 else 0)),
            y=alt.Y("记录数:Q", title=None, axis=alt.Axis(tickMinStep=1)),
            color=alt.condition(alt.datum["记录数"] == max(counts.values()), alt.value(terra), alt.value(pine)),
            tooltip=[mode + ":O", "记录数:Q"])
    chart = chart.properties(height=225, background="transparent").configure_view(stroke=None)
    chart = chart.configure_axis(labelColor=ink, labelFontSize=12, gridColor=grid, titleColor=ink,
                                 domainColor=grid, tickColor=grid)
    st.altair_chart(chart, width="stretch", theme=None)
    if mode == "发震时段":
        if dataset.get("archive"):
            st.caption(f"按世界时{unit}汇总，仅列出有匹配记录的时段。")
        else:
            st.caption(f"按世界时{unit}汇总。横轴标注分组起点，首尾分组可能只覆盖部分时段。")
    elif mode == "震级区间":
        st.caption("每档包含下限，不含上限。不同震级类型按原值统计。")
    else:
        note = "仅展示本页点位，下载包含全部结果。" if len(rows) > PAGE_SIZE else ""
        st.caption("圆点大小表示震级，位置为目录给出的经纬度。" + note)


def _page(rows, prefix, historical):
    """Bound both the event picker and the marker payload, while keeping every record accessible."""
    if historical:
        st.caption("历史记录按震级从高到低排列，同震级按时间从近到远排列。")
    if len(rows) <= PAGE_SIZE:
        return rows
    pages = math.ceil(len(rows) / PAGE_SIZE)
    page = st.number_input(f"记录页 · 共 {pages} 页，每页最多 {PAGE_SIZE} 条",
                           min_value=1, max_value=pages, value=1, step=1, key=prefix + "_page")
    start = (page - 1) * PAGE_SIZE
    return rows[start:start + PAGE_SIZE]


def _worksheet():
    """An empty worksheet is independent of the live event catalog."""
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["核对环节", "核对项", "事件甲", "甲的出处与时间", "事件乙", "乙的出处与时间", "差异与待核实项"])
    for section, topics in (
        ("确定事件", ["事件编号及发震时间", "资料截止时间与时区"]),
        ("材料线索", ["官方报告", "深度访谈", "现场观察", "档案资料", "公开新闻", "影像或数据"]),
        ("过程记录", ["政策依据", "地方协调", "现场行动"]),
        ("比较问题", ["预警时间", "部门协作", "资源配置", "人员疏散", "次生灾害"]),
    ):
        for topic in topics:
            writer.writerow([section, topic, "", "", "", "", ""])
    return output.getvalue().encode("utf-8-sig")


def _exercise():
    with st.expander("教学练习 · 如何核对一次地震的响应过程"):
        st.caption("以下为独立的课堂提纲。地震目录只提供观测记录，无法据此确认现场行动。")
        st.write("1. 先记录事件编号和发震时刻，再分别查找当地通报、访谈、现场观察、档案、报道或影像。")
        st.write("2. 按时间整理每条材料，区分政策发布、地方协调和现场执行。无出处的环节留空。")
        st.write("3. 比较不同事件时，分别列出预警、协作、资源、疏散和次生灾害方面的佐证与分歧。")
        st.download_button("下载空白核对表", _worksheet(), "课堂练习_双案核对表.csv",
                           "text/csv", on_click="ignore")


def tab_search_viz():
    st.title("地震目录")
    historical = _archive_mode("catalog")
    if historical:
        dataset, filters = _archive_view("catalog")
    else:
        filters = _filters("catalog")
        dataset = source.usgs_dataset(filters["min_mag"]) if filters else None
    if not filters:
        return
    if not historical and dataset["fetched_at"] is None:
        st.warning("USGS 周报暂不可用。可切换上方的本地历史样本，或稍后重试在线周报。")
        st.button("重试 USGS 周报", key="search_retry")
        st.markdown(SOURCES)
        return
    rows = _select(dataset, filters)
    _origin(dataset, filters)
    if not rows:
        st.info("当前范围没有匹配的记录。可清空关键词、扩大时段或降低最低震级。")
    else:
        with st.container(horizontal=True, horizontal_alignment="distribute"):
            st.metric("匹配记录", len(rows), width="content")
            st.metric("最大震级", f"M{max(e['magnitude'] for e in rows)}", width="content")
            for m in (5, 6):
                st.metric(f"震级 ≥ {m}", sum(e["magnitude"] >= m for e in rows), width="content")
        page = _page(rows, "catalog", historical)
        chart, record = st.columns([1.35, 1], gap="large")
        with chart:
            _chart(rows, dataset, filters, page)
        with record:
            _record(page, "catalog")
        st.subheader("记录明细")
        st.dataframe([_columns(e) for e in page], hide_index=True, width="stretch",
                     column_config={"事件页": st.column_config.LinkColumn(display_text="查阅")})
        _downloads(rows, dataset, filters)
    _sources(dataset)
    _exercise()


def _segments(points):
    """Avoid drawing a line across the entire Pacific when crossing the date line."""
    segment = []
    for _, lat, lon in points:
        if segment and abs(lon - segment[-1][1]) > 180:
            yield segment
            segment = []
        segment.append([lat, lon])
    if segment:
        yield segment


def _view_center(rows, track):
    """Keep Pacific tracks intact, or fit the narrowest arc spanning the epicentres."""
    if track:
        path = track["points"]
        return path[len(path) // 2][2]
    lons = sorted(e["lon"] for e in rows)
    if not lons:
        return 0
    gap, edge = max((b - a, b) for a, b in zip(lons, lons[1:] + [lons[0] + 360]))
    center = edge + (360 - gap) / 2
    return center - 360 if center > 180 else center


def _display_lon(lon, center):
    """Use an adjacent copy of the map only for display, preserving source coordinates."""
    if lon > center + 180:
        return lon - 360
    if lon < center - 180:
        return lon + 360
    return lon


def _popup(event):
    # The marker HTML contains validated IDs and numeric data, never arbitrary place names.
    title = f"M{event['magnitude']} · {escape(event['id'])}"
    link = (f'<a href="{escape(event["source_url"])}" target="_blank" rel="noopener noreferrer">'
            '查阅 USGS 事件页</a>' if event["source_url"] else "")
    return f"<b>{title}</b><br>{event['date']}<br>{link}"


def _map(rows, track, highlight, selected):
    import folium
    from branca.element import MacroElement, Template

    class EventPopup(MacroElement):
        """Use Leaflet's own popup so a failed jQuery request cannot blank the map."""
        _template = Template("""
            {% macro script(this, kwargs) %}
            {{this._parent.get_name()}}.bindPopup({{this.content | tojson}}, {maxWidth: 310});
            {% endmacro %}
        """)

        def __init__(self, event):
            super().__init__()
            self.content = _popup(event)

    center = _view_center(rows, track)
    world = folium.Map(location=[18, center], zoom_start=1, tiles="OpenStreetMap", control_scale=True)
    # Simple shapes do not need icon fonts, Bootstrap or marker plugins.
    world.default_js = [item for item in world.default_js if item[0] == "leaflet"]
    world.default_css = [item for item in world.default_css if item[0] == "leaflet_css"]
    locations = []
    # Draw the current record last so nearby older epicentres cannot mask its popup.
    for e in sorted(rows, key=lambda row: (row["id"] == selected, row["time_ms"])):
        location = [e["lat"], _display_lon(e["lon"], center)]
        color = TERRA if highlight and e["magnitude"] >= 6 else PINE
        if e["id"] == selected:
            folium.CircleMarker(location, radius=13, weight=2, color=TERRA, fill=False,
                                interactive=False).add_to(world)
        marker = folium.CircleMarker(location, radius=max(3, min(11, 2 + e["magnitude"])),
                                     color="#FFFFFF", weight=.8, fill=True, fill_opacity=.85,
                                     fill_color=color, tooltip=f"M{e['magnitude']} · {e['id']}")
        marker.add_child(EventPopup(e)).add_to(world)
        locations.append(location)
    if track:
        points = [(t, lat, _display_lon(lon, center)) for t, lat, lon in track["points"]]
        for line in _segments(points):
            if len(line) >= 2:
                folium.PolyLine(line, color="#6571A6", weight=3, opacity=.92,
                                tooltip=f"历史路径 · {track['name']}").add_to(world)
            locations.extend(line)
        for i, label in ((0, "首条记录"), (-1, "末条记录")):
            when, lat, lon = points[i]
            folium.CircleMarker([lat, lon], radius=5, color="#444F88", fill=True, fill_opacity=1,
                                tooltip=f"{track['name']} · {label} · {when}").add_to(world)
    if locations:
        latitudes, longitudes = zip(*locations)
        world.fit_bounds([[min(latitudes), min(longitudes)], [max(latitudes), max(longitudes)]],
                         padding=(20, 20), max_zoom=8)
    return world


def _track_info(tracks):
    if not tracks:
        st.caption(f"[日本气象厅历史档案]({source.JMA_BEST_TRACK})暂不可用，未添加替代路径。")
        st.button("重试历史路径", key="track_retry")
        return None
    track = st.selectbox("历史气旋 · 独立于地震筛选", tracks, key="map_track",
                         format_func=lambda t: f"{t['id']} · {t['name']}")
    first, last = track["points"][0], track["points"][-1]
    st.caption(f"蓝紫线为气旋历史路径。{first[0][:10]} 至 {last[0][:10]}，"
               f"共 {len(track['points'])} 个中心位置。端点仅表示首末记录。")
    return track


def _track_table(track):
    st.subheader("历史气旋路径")
    st.caption(f"日本气象厅东京台风中心 · 2026 年西北太平洋最佳路径档案 · 修订于 {track['revision']}。"
               "仅供历史对照，不提供当前预报。")
    st.markdown(f"[原始路径文件]({source.JMA_BEST_TRACK})　·　"
                "[格式说明](https://www.jma.go.jp/jma/jma-eng/jma-center/rsmc-hp-pub-eg/Besttracks/e_format_bst.html)")
    with st.expander("按时刻核对气旋中心"):
        rows = [{"时间（UTC）": t, "纬度": lat, "经度": lon} for t, lat, lon in track["points"]]
        st.dataframe(rows, hide_index=True, width="stretch")
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(["气旋编号", "名称", "时间（UTC）", "纬度", "经度", "档案修订", "来源"])
        for when, lat, lon in track["points"]:
            writer.writerow([track["id"], _csv_value(track["name"]), when, lat, lon,
                             track["revision"], track["source_url"]])
        st.download_button("下载所选气旋历史路径", output.getvalue().encode("utf-8-sig"),
                           file_name=f"历史气旋_{track['id']}.csv", mime="text/csv", on_click="ignore")


def _archive_map(rows, filters, highlight, selected):
    """Use Streamlit's local renderer. No tile requests or remote scripts."""
    import altair as alt
    import pandas as pd

    west, south, east, north = filters["bounds_wsen"]
    dark = st.session_state.get("dark_mode")
    ink, grid = ("#D2E1DE", "#3B5C5A") if dark else ("#455E5D", "#DCE3DD")
    pine, terra = ("#67B9AD", "#F0926D") if dark else (PINE, TERRA)
    data = pd.DataFrame([{
        "东经": e["lon"], "北纬": e["lat"], "震级": e["magnitude"],
        "发震时间": e["date"], "地点原文": e["region"], "编号": e["id"],
        "选中": e["id"] == selected["id"], "突出": highlight and e["magnitude"] >= 6,
    } for e in sorted(rows, key=lambda e: (e["id"] == selected["id"], e["magnitude"]))])
    base = alt.Chart(data).encode(
        x=alt.X("东经:Q", title="东经（°）", scale=alt.Scale(domain=[west, east], nice=False, zero=False)),
        y=alt.Y("北纬:Q", title="北纬（°）", scale=alt.Scale(domain=[south, north], nice=False, zero=False)),
        tooltip=["编号:N", "发震时间:N", "地点原文:N", "震级:Q", "东经:Q", "北纬:Q"])
    dots = base.mark_circle(clip=True, opacity=.85, strokeWidth=.7, stroke="#fff").encode(
        size=alt.Size("震级:Q", scale=alt.Scale(domain=[4.5, 8], range=[44, 450]), legend=None),
        color=alt.condition(alt.datum["突出"], alt.value(terra), alt.value(pine)))
    ring = base.transform_filter(alt.datum["选中"]).mark_circle(
        clip=True, filled=False, stroke=terra, size=760, strokeWidth=2)
    chart = (dots + ring).properties(height=398, background="transparent").interactive()
    chart = chart.configure_axis(gridColor=grid, labelColor=ink, titleColor=ink, tickColor=grid,
                                 domainColor=grid, labelFontSize=12)
    st.altair_chart(chart, theme=None, width="stretch")
    legend = "橙色实心点表示 M≥6。" if highlight else ""
    st.caption(f"离线震中点位图　·　经纬网定位，无在线底图。圆点大小表示震级，外圈为选中记录。{legend}"
               "滚轮缩放，拖动平移，双击复位。")


def tab_map():
    st.title("态势地图")
    historical = _archive_mode("map")
    with st.container(horizontal=True, gap="large"):
        show_points = st.toggle("地震目录", value=True, key="history_eq" if historical else "m_eq")
        highlight = st.toggle("突出显示 M≥6 震中", value=True, key="history_rs" if historical else "m_rs")
        show_tracks = not historical and st.toggle("2026 年历史气旋", value=True, key="m_ty")
    if not (show_points or highlight or show_tracks):
        st.info("选择一个图层查看分布。")
        return
    show_quakes = show_points or highlight
    if historical:
        dataset, filters = _archive_view("map")
    else:
        filters = _filters("map") if show_quakes else None
    if show_quakes and not filters:
        return
    if highlight and not show_points:
        filters["min_mag"] = max(filters["min_mag"], 6)
        st.caption(f"仅保留震级不低于 {filters['min_mag']:g} 的震中。")
    if not historical:
        dataset = source.build_dataset(filters["min_mag"] if show_quakes else 0,
                                       include_usgs=show_quakes, include_typhoons=show_tracks)
    rows = []
    if show_quakes:
        if not historical and dataset["fetched_at"] is None:
            st.warning("USGS 周报暂不可用。可切换上方的本地历史样本查看离线震中点位图。")
            st.button("重试 USGS 周报", key="map_retry")
            st.markdown(SOURCES)
        else:
            _origin(dataset, filters)
            rows = _select(dataset, filters)
            if not rows:
                st.info("当前范围没有匹配的地震记录。")
    if not rows and not dataset["typhoon_tracks"]:
        if show_tracks:
            _track_info([])
        if show_quakes and (historical or dataset["fetched_at"]):
            _sources(dataset)
        return
    markers = _page(rows, "map", historical) if rows else []
    panel, details = st.columns([1.85, 1], gap="large")
    selected = None
    with details:
        if rows:
            st.markdown(f"**{len(rows)} 条地震记录**")
            selected = _record(markers, "map")
        track = _track_info(dataset["typhoon_tracks"]) if show_tracks else None
    with panel:
        if historical:
            _archive_map(markers, filters, highlight, selected)
        else:
            try:
                from streamlit_folium import st_folium
                figure = _map(markers, track, highlight, selected and selected["id"])
                st_folium(figure, height=420, use_container_width=True, returned_objects=[])
            except ImportError:
                st.info("地图组件暂不可用。仍可查阅记录和下载数据。")
            else:
                if rows:
                    legend = "圆点大小表示震级，橙色外圈标记当前记录。"
                    if highlight:
                        legend += "橙色实心点表示 M≥6，与隐患等级无关。"
                    st.caption(legend)
                st.caption("底图由 [OpenStreetMap 贡献者](https://www.openstreetmap.org/copyright) 提供　·　"
                           "[反馈底图问题](https://www.openstreetmap.org/fixthemap)")
        if len(markers) < len(rows):
            st.caption(f"本页绘制 {len(markers)} 个震中，翻页查阅其余点位。下载保留全部筛选结果。")
    if rows:
        _downloads(rows, dataset, filters)
        _sources(dataset)
    if track:
        _track_table(track)
