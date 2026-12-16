"""Validated public deep links. Shared URLs never contain draft or review data."""
from dossiers import DOSSIERS
from zhengzhou_report import REPORT

PUBLIC_KEYS = {"story", "workspace", "case", "section", "node", "compare"}
BOOKS = {d["key"] for d in DOSSIERS}
LANES = {"预警与响应": "alert", "雨情与汛情": "rain", "山丘区": "hill",
         "京广北隧道": "tunnel", "地铁五号线": "metro"}
SECTIONS = {"timeline", "photos", "rain", "findings", "course", "sources"}
FEATURE = "zhengzhou-2021"


def event_id(row):
    stamp = row["time"][5:].replace("-", "").replace(":", "").replace(" ", "-")
    return stamp + "-" + LANES[row["lane"]]


EVENT_IDS = [event_id(row) for row in REPORT["events"]]


def entry_route(params):
    args = {k: v for k, v in params.items() if k in PUBLIC_KEYS}
    if any(not isinstance(v, str) for v in args.values()):
        return {}
    if args == {"workspace": "review"}:
        return {"next_module": "材料工作台"}
    if set(args) == {"story"}:
        view = {"huining-2026": "会宁地震", "reports": "调查报告", "updates": "通报与报道",
                "search": "查其他事件", "build": "生成专题"}.get(args["story"])
        return {"next_module": "事件跟踪", "watch_entry": view} if view else {}
    key = args.get("case")
    if key not in BOOKS:
        return {}
    route = {"next_module": "研究首页", "read_key": key}
    if set(args) == {"case"}:
        return route
    if set(args) == {"case", "node"} and key == FEATURE and args["node"] in EVENT_IDS:
        return {**route, "reader_location": {"section": "timeline", "node": args["node"]}}
    if set(args) == {"case", "compare"} and args["compare"] in BOOKS - {key}:
        return {**route, "next_module": "双案对照", "reader_location": {"second": args["compare"]}}
    if set(args) == {"case", "section"} and args["section"] in SECTIONS:
        if key != FEATURE and args["section"] in {"timeline", "rain"}:
            return {}
        return {**route, "reader_location": {"section": args["section"]}}
    return {}
