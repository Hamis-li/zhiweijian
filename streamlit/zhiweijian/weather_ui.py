"""城市天气。仅使用已有的地点查询与当前天气接口。"""
from __future__ import annotations

import csv
from html import escape
import io
import re

import streamlit as st

import data_online


_METRICS = data_online.WEATHER_FIELDS
_DIRECTIONS = ("北", "东北", "东", "东南", "南", "西南", "西", "西北")


def _report(coord, weather):
    """保留来源的本地时次与数值精度，不用访问时间、其他城市或零值填补。"""
    if not isinstance(weather, dict) or weather.get("available") is not True:
        return None
    stamp = weather.get("time")
    at = data_online.weather_time(stamp)
    values = data_online.weather_values(weather)
    if at is None or all(value is None for value in values.values()):
        return None
    lat, lon, city = coord
    interval = weather.get("interval")
    offset = weather.get("utc_offset_seconds")
    return {
        "city": " ".join(str(city).split()), "lat": lat, "lon": lon, "time": at,
        "source": weather.get("source") or "Open-Meteo", "stamp": stamp, "values": values,
        "direction": data_online.weather_direction(weather.get("wind_direction_10m"), values["wind_speed_10m"]),
        "interval": interval if type(interval) is int and interval > 0 else None,
        "offset": offset if type(offset) is int and abs(offset) < 86400 else None,
        "zone": weather.get("timezone"),
        "unit_mismatches": weather.get("unit_mismatches", []),
        "partial": weather.get("partial", False),
        "grid": data_online.weather_point(weather.get("grid_latitude"), weather.get("grid_longitude")),
    }


def _duration(seconds):
    if not seconds:
        return "未提供"
    if seconds % 3600 == 0:
        return f"{seconds // 3600} 小时"
    if seconds % 60 == 0:
        return f"{seconds // 60} 分钟"
    return f"{seconds} 秒"


def _offset_label(report):
    offset = report["offset"]
    if offset is None or report["time"].tzinfo is not None:
        return ""
    hours, rem = divmod(abs(offset), 3600)
    minutes, seconds = divmod(rem, 60)
    sign = "+" if offset >= 0 else "-"
    stamp = f" UTC{sign}{hours:02d}:{minutes:02d}"
    return stamp + (f":{seconds:02d}" if seconds else "")


def _bearing(report):
    if report["values"]["wind_speed_10m"] == 0:
        return "风速为零", "本次不判读风向。"
    angle = report["direction"]
    if angle is None:
        return "暂无风向", "风向或风速缺失，未作推断。"
    name = _DIRECTIONS[int((angle + 22.5) // 45) % 8]
    return f"{name}风　{angle}°", "圆点标出风的来向，正北为 0°，顺时针计。"


def _coordinate(lat, lon):
    north = "北纬" if lat >= 0 else "南纬"
    east = "东经" if lon >= 0 else "西经"
    return f"{north} {abs(lat):.3f}°　{east} {abs(lon):.3f}°"


def _safe_text(value):
    """地名来自检索接口或用户输入，避免表格软件将其当作公式。"""
    value = " ".join(str(value).split())
    return "'" + value if value.startswith(("=", "+", "-", "@")) else value


def _csv(report):
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["匹配城市", "查询纬度（°）", "查询经度（°）", "地点当地时间", "来源"] +
                    [f"{label}（{unit}）" for _, label, unit, _, _ in _METRICS] +
                    ["10 米风向（°）", "降水累计时长", "时区", "UTC 偏移（秒）",
                     "网格中心纬度（°）", "网格中心经度（°）", "统计范围", "单位不符的项目"])
    writer.writerow([_safe_text(report["city"]), report["lat"], report["lon"],
                     report["stamp"], _safe_text(report["source"])] +
                    [report["values"][key] for key, *_ in _METRICS] +
                    [report["direction"], _duration(report["interval"]), _safe_text(report["zone"] or ""),
                     report["offset"], *(report["grid"] or (None, None)), "模式网格单个时次，缺测留空",
                     "、".join(report["unit_mismatches"])])
    return output.getvalue().encode("utf-8-sig")


def _wind_and_scope(report, dark):
    title, detail = _bearing(report)
    angle = report["direction"]
    marker = f'<i style="transform:rotate({angle}deg)"></i>' if angle is not None else ""
    mode = "wx-night" if dark else ""
    grid = _coordinate(*report["grid"]) if report["grid"] else "未提供"
    rain = (f"降水量为该时次之前 {_duration(report['interval'])}的累计值。" if report["interval"] else
            "缺少降水累计时长，不能据此计算小时或全天雨量。")
    if report["values"]["precipitation"] is None:
        rain = "降水量缺测，本次未作估算。"
    st.html("""
        <style>
        .wx-panel {--ink:#102f34;--pine:#0d5554;--accent:#c45530;--muted:#486461;--line:#c9d7d1;
            color:var(--ink);display:grid;grid-template-columns:1.05fr 1fr;align-items:center;
            gap:28px;border-block:1px solid var(--line);padding:24px 0}
        .wx-panel.wx-night {--ink:#eef5ef;--pine:#a8d9cb;--accent:#ffac83;
            --muted:#c0d4d1;--line:#416065}
        .wx-wind {display:flex;gap:26px;align-items:center}
        .wx-wind strong {display:block;color:var(--pine);font:600 1.48rem var(--zw-serif,serif);margin:6px 0}
        .wx-panel small {display:block;font-size:.86rem;line-height:1.65;color:var(--muted)}
        .wx-panel b {font-size:.95rem;color:var(--ink)}
        .wx-panel .wx-rose {width:122px;height:122px;flex:none;position:relative;
            border-radius:50%;border:1px solid var(--line);color:var(--muted);font-size:12px}
        .wx-rose span {position:absolute;line-height:1;transform:translate(-50%,-50%)}
        .wx-rose::before, .wx-rose::after {content:"";position:absolute;background:var(--line)}
        .wx-rose::before {width:1px;height:56%;left:50%;top:22%}
        .wx-rose::after {height:1px;width:56%;left:22%;top:50%}
        .wx-rose i {display:block;position:absolute;z-index:1;top:20%;left:calc(50% - 1px);
            height:30%;width:2px;transform-origin:bottom center;background:var(--accent)}
        .wx-rose i::before {content:"";display:block;border-radius:50%;width:10px;height:10px;
            position:absolute;top:-5px;left:-4px;background:var(--accent)}
        .wx-scope {padding-left:28px;border-left:1px solid var(--line);line-height:1.65}
        .wx-scope b {display:block;margin:3px 0 9px;font-variant-numeric:tabular-nums}
        </style>""" + f"""
        <section class="wx-panel {mode}" aria-label="风向与统计范围">
          <div class="wx-wind">
            <div class="wx-rose" aria-hidden="true">
              <span style="left:50%;top:10%">北</span><span style="left:90%;top:50%">东</span>
              <span style="left:50%;top:90%">南</span><span style="left:10%;top:50%">西</span>{marker}
            </div>
            <div><small>10 米风向</small><strong>{title}</strong><small>{detail}</small></div>
          </div>
          <div class="wx-scope"><small>查询坐标</small>
            <b>{_coordinate(report['lat'], report['lon'])}</b>
            <small>模式网格中心　{grid}</small>
            <small>{rain}</small>
          </div>
        </section>""")


def tab_weather():
    dark = st.session_state.get("dark_mode", False)
    heading, search = st.columns([1.7, 1], vertical_alignment="center")
    heading.title("城市天气")
    city = search.text_input("城市（在线搜索）", value="北京", placeholder="城市名，至少两个字符").strip()
    if len(city) < 2:
        st.info("请输入至少两个字符的城市名。")
        return
    coord = data_online.geocode_online(city)
    if not coord:
        st.warning("未能定位该城市，请检查城市名或稍后重试。")
        st.button("重试定位", key="weather_retry_location")
        return
    weather = data_online.fetch_weather(*coord)
    report = _report(coord, weather)
    if not report:
        st.warning("天气获取失败，当前资料不完整或暂时不可用。请稍后重试。")
        st.button("重试天气", key="weather_retry")
        return

    accent = "#FFAC83" if dark else "#BC4F2D"
    ink = "#EEF5EF" if dark else "#102F34"
    st.html(f"""<style>
        .st-key-weather_bulletin [data-testid=stAlertContainer] {{
            background:transparent;border-radius:0;border:0;border-left:3px solid {accent};
            padding:6px 14px;color:{ink};
        }}
        .st-key-weather_bulletin [data-testid=stAlert] p,
        .st-key-weather_bulletin [data-testid=stMetricValue] p {{ color:{ink}; }}
        .st-key-weather_bulletin [data-testid=stColumn]:first-child [data-testid=stMetricValue] p {{
            color:{accent}; }}
    </style>""")
    # st.info 接受 Markdown，地名只作为文字展示。
    name = re.sub(r"([\\_*{}\[\]()!#|~$\x60])", r"\\\1", escape(report["city"]))
    stamp = report["stamp"].replace("T", " ", 1)
    with st.container(key="weather_bulletin"):
        st.info(f"**{name}**　·　当地时间 {stamp}{_offset_label(report)}　·　Open-Meteo")
        for column, (key, label, unit, _, _) in zip(st.columns(4), _METRICS):
            value = report["values"][key]
            if key == "precipitation" and report["interval"]:
                label = f"此前 {_duration(report['interval'])}降水量"
            column.metric(label, f"{value} {unit}" if value is not None else "缺测")
    if report["unit_mismatches"]:
        st.caption("以下项目的返回单位与请求不符，已留空。可重新查询。　" + "、".join(report["unit_mismatches"]))
    _wind_and_scope(report, dark)
    note, action = st.columns([2.6, 1], vertical_alignment="center")
    note.caption("[Open-Meteo 模式资料](https://open-meteo.com/en/docs) 仅代表单个网格的一个时次。"
                 "地名取首个匹配结果，请核对坐标。完整结果缓存 10 分钟。")
    if report["partial"] or any(value is None for value in report["values"].values()):
        st.button("重新查询缺测项", key="weather_retry_partial")
    action.download_button("下载天气记录（CSV）", _csv(report),
                           file_name=f"城市天气_{report['time']:%Y%m%d_%H%M}.csv",
                           mime="text/csv", on_click="ignore", width="stretch")
