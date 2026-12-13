"""Map the current timeline. Only public boundary geometry may be cached globally."""
from collections import defaultdict
from math import isfinite

import streamlit as st


_UNKNOWN = "地区待核对"
_PICK = "case_atlas_regions"
_SCALE = ((0, "#e1e6ec", "无记录"), (1, "#bde4e4", "1"), (2, "#6db8c1", "2–3"),
          (4, "#277e93", "4–6"), (7, "#12495e", "≥7 条"))
_AREA_SELECT = [{"name": "area", "select": {"type": "point", "fields": ["地区"],
                                             "toggle": False, "clear": False}}]
_NAMES = {
    **{s + "省": s for s in ("河北 山西 辽宁 吉林 黑龙江 江苏 浙江 安徽 福建 江西 山东 河南 湖北 湖南 "
                             "广东 海南 四川 贵州 云南 陕西 甘肃 青海 台湾").split()},
    **{s + "市": s for s in ("北京", "上海", "天津", "重庆")},
    "广西壮族自治区": "广西", "西藏自治区": "西藏", "内蒙古自治区": "内蒙古",
    "宁夏回族自治区": "宁夏", "新疆维吾尔自治区": "新疆",
    "香港特别行政区": "香港", "澳门特别行政区": "澳门",
}
_NAMES.update({s: s for s in _NAMES.values()})


def _area(row):
    # Never guess a province from an arbitrary place name or from the event title.
    value = row.get("province")
    return _NAMES.get(value.strip(), _UNKNOWN) if isinstance(value, str) else _UNKNOWN


def _point(row):
    lon, lat = row.get("lon"), row.get("lat")
    if (type(lon) in (float, int) and type(lat) in (float, int)
            and -180 <= lon <= 180 and -90 <= lat <= 90):
        return lon, lat
    return None


def _group(rows):
    areas, points = defaultdict(list), defaultdict(list)
    for row in rows:
        area = _area(row)
        areas[area].append(row)
        point = _point(row)
        if point is not None:
            points[area, point].append(row)
    return areas, points


def _stats(area, rows):
    return {"地区": area, "记录数": len(rows),
            "有坐标": sum(_point(r) is not None for r in rows),
            "审核材料数": sum(len(r.get("sources", [])) for r in rows)}


def _xy(x, y):
    # Vega's identity projection uses screen coordinates (positive y downwards).
    if not isfinite(x) or not isfinite(y):
        raise ValueError("底图坐标无效")
    return [float(x), -float(y)]


@st.cache_resource(ttl=300, show_spinner="正在准备省级边界…")
def _basemap():
    from viz_academic import _prep_geometry, load_provinces

    # Reuse the academic module's local map, DataV cache and fixed public URL.
    # No search terms, user records or selected viewport are passed to it.
    try:
        pack = load_provinces()
        if not pack:
            return None
        geom = _prep_geometry(pack)
        polygons = {}
        for feature in geom["main"] + geom["sea"]:
            area = _NAMES.get(feature["name"], "")
            rings = [[[_xy(x, y) for x, y in ring]] for ring in feature["rings_xy"]]
            polygons.setdefault(area, []).extend(rings)
        if not set(_NAMES.values()).issubset(polygons):
            return None
        outline = [[_xy(x, y) for x, y in line] for line in geom["border"] + geom["island"]]
        if geom["projected"] and (not geom["border"] or not geom["island"]):
            # The local projected package stores these separately from province faces.
            return None
        return polygons, outline, geom["fwd_draw"], geom["attrib"]
    except (OSError, ValueError, KeyError, AttributeError, IndexError, TypeError, ArithmeticError):
        return None


def _features(areas, points, base, selected):
    polygons, outline, project, _ = base
    features = []
    for area, rings in polygons.items():
        rows = areas.get(area, [])
        n = len(rows)
        color = next(c for low, c, _ in reversed(_SCALE) if n >= low)
        features.append({
            **_stats(area, rows), "范围": "省级汇总" if area else "底图边界",
            "geometry": {"type": "MultiPolygon", "coordinates": rings},
            "fill": color, "stroke": "#344e63" if area else "#7a8995", "width": 0.6,
            "alpha": 0.34 if selected and area and area not in selected else 1,
        })
    if outline:
        features.append({"范围": "底图边界", "地区": "", "fill": "transparent",
                         "geometry": {"type": "MultiLineString", "coordinates": outline},
                         "stroke": "#344e63", "width": 0.8, "alpha": 1})
    if project:
        for (area, (lon, lat)), rows in points.items():
            if selected and area not in selected:
                continue
            features.append({
                **_stats(area, rows), "范围": f"同点汇总 · 经度 {lon} · 纬度 {lat}",
                "geometry": {"type": "Point", "coordinates": _xy(*project(lon, lat))},
                "fill": "#c54b1f", "stroke": "#ffffff", "width": 1.25, "alpha": 1,
            })
    # Vega-Lite fits a FeatureCollection. Bare geometries in that collection
    # yield an empty projected extent, even if the coordinates are valid.
    for f in features:
        f["feature"] = {"type": "Feature", "geometry": f.pop("geometry"), "properties": {}}
    return features


def _map_spec(features):
    # Keep mixed Polygon/Point arrays inside a layer, outside Arrow's column inference.
    encoding = {
        "shape": {"field": "feature", "type": "geojson"},
        "tooltip": [{"field": s, "type": "nominal"}
                    for s in ("地区", "范围", "记录数", "有坐标", "审核材料数")],
    }
    for channel, field in (("fill", "fill"), ("stroke", "stroke"),
                           ("strokeWidth", "width"), ("opacity", "alpha")):
        encoding[channel] = {"field": field, "scale": None,
                             "type": "nominal" if field in ("fill", "stroke") else "quantitative"}
    return {
        "height": 475,
        "layer": [{"data": {"values": features}, "mark": {"type": "geoshape", "cursor": "pointer"},
                   "projection": {"type": "identity"}, "encoding": encoding,
                   "params": _AREA_SELECT}],
        "config": {"view": {"stroke": None}},
    }


def _scatter_spec(points, selected):
    values = [{**_stats(a, events), "经度": x, "纬度": y, "活跃": not selected or a in selected}
              for (a, (x, y)), events in points.items()]
    encoding = {axis: {"field": field, "type": "quantitative", "scale": {"zero": False}}
                for axis, field in (("x", "经度"), ("y", "纬度"))}
    encoding.update({
        "size": {"field": "记录数", "type": "quantitative", "scale": {"range": [50, 200]}, "legend": None},
        "opacity": {"condition": {"test": "datum['活跃']", "value": 0.9}, "value": 0.2},
        "tooltip": [{"field": s, "type": "nominal"} for s in ("地区", "经度", "纬度", "记录数", "审核材料数")],
    })
    return {"height": 310, "layer": [{"data": {"values": values}, "params": _AREA_SELECT,
                                     "mark": {"type": "circle", "cursor": "pointer", "color": "#277e93"},
                                     "encoding": encoding}]}


def _picked(chart_key, options):
    choice = st.session_state[chart_key].selection.get("area", [])
    if choice and choice[0].get("地区") in options:
        area = choice[0]["地区"]
        current = st.session_state[_PICK]
        st.session_state[_PICK] = [r for r in current if r != area] if area in current else [*current, area]


def render_atlas(rows):
    """Return the visible rows in timeline order, retaining all evidence fields."""
    if not rows:
        return []
    total = len(rows)
    missing = [row for row in rows if _point(row) is None]
    if missing and st.checkbox("只核对缺少有效坐标的记录"):
        rows = missing
    areas, points = _group(rows)
    options = sorted(areas, key=lambda a: (a == _UNKNOWN, -len(areas[a]), a))
    if _PICK in st.session_state:
        st.session_state[_PICK] = [a for a in st.session_state[_PICK] if a in areas]
    selected = st.multiselect("地图地区", options, key=_PICK, placeholder="全部地区，可多选")
    visible = [r for r in rows if not selected or _area(r) in selected]
    located = sum(_point(r) is not None for r in visible)
    st.caption(f"已选 {len(visible)} / {total} 条记录 · 有坐标 {located} 条 · "
               f"缺少有效坐标 {len(visible) - located} 条。同一灾害可有多条记录。")
    if _UNKNOWN in areas:
        st.caption(f"检索结果中有 {len(areas[_UNKNOWN])} 条地区名称未匹配省级行政区，"
                   "可选「地区待核对」查看。未填写坐标的记录不会用省会位置代替。")
    mappable = bool(points) or any(a != _UNKNOWN for a in areas)
    base = _basemap() if mappable else None
    spec = None
    if base:
        try:
            spec = _map_spec(_features(areas, points, base, selected))
        except (ValueError, ArithmeticError):
            base = None
    if not base and mappable:
        st.info("省级底图暂不可用，可继续筛选地区和核对来源。")
        if points:
            spec = _scatter_spec(points, selected)
    if spec:
        st.caption("点击有记录的区域或圆点可选中或取消该地区。下方时间线、来源和下载随选区更新。")
        chart, summary = st.columns([3, 2])
        with chart:
            chart_key = "case_atlas_map_" + "_".join(selected)
            st.vega_lite_chart(spec=spec, width="stretch", theme=None, key=chart_key,
                               on_select=lambda: _picked(chart_key, options), selection_mode="area")
            if base:
                st.caption(base[3] or "底图来源为已配置的本地省级边界。")
            else:
                st.caption("经纬度散点按市县级代表位置汇总，仅用于核对原始坐标。")
    else:
        summary = st.container()
    with summary:
        if base:
            # Legend comes exclusively from the local palette, never from user data.
            chips = "".join(f'<span><b style="color:{c}">■</b> {label}</span>' for _, c, label in _SCALE)
            st.html('<div style="display:flex;flex-wrap:wrap;gap:0.7em;font-size:0.9rem">' + chips + '</div>')
            st.caption("省级汇总按地区字段归类，未选地区淡显。")
            if located:
                st.caption("橙点为市县级代表位置，省内相同坐标合并显示，仅供概览。"
                           if base[2] else "本机缺少坐标转换工具，仅展示省级汇总。")
        st.markdown("**地区记录与坐标覆盖**")
        st.dataframe([_stats(a, areas[a]) for a in options if not selected or a in selected],
                     hide_index=True, width="stretch", height="auto")
    return visible
