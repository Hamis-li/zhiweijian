"""待审材料的校验、关联、检索和离线回放。只操作调用方提供的内存数据。"""
import hashlib
import json
import re
from datetime import date
from urllib.parse import urlsplit


SCHEMA = "zhiweijian.cases.v1"
MAX_SIZE = 2 * 1024 * 1024
MAX_ITEMS = 50
DIMENSIONS = ("事件概况", "风险因素", "应急处置措施", "经验教训")


def _check(condition, message):
    if not condition:
        raise ValueError(message)


def _object(pairs):
    result = dict(pairs)
    _check(len(result) == len(pairs), "JSON 存在重复字段。")
    return result


def _text(field, value, limit, optional=False):
    _check(isinstance(value, str) and len(value) <= limit, f"{field} 需要不超过 {limit} 字的文本。")
    value = value.strip()
    _check(optional or value, f"{field} 不能为空。")
    _check(not re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff]", value),
           f"{field} 含无效字符。")
    return value


def validate_material(row):
    _check(isinstance(row, dict) and set(row) == {"title", "source_url", "source_id", "evidence"},
           "字段不符合待审材料格式。")
    title = _text("标题", row["title"], 300)
    source_id = _text("文章编号", row["source_id"], 128, optional=True)
    url = _text("链接", row["source_url"], 2048, optional=True)
    if url:
        _check(not re.search(r"[\s\\]", url), "链接格式无效。")
        try:
            parts = urlsplit(url)
            valid = (parts.scheme in ("http", "https") and parts.hostname
                     and parts.username is None and parts.port != 0)
        except ValueError:
            valid = False
        _check(valid, "需要不含登录凭据的 HTTP 或 HTTPS 来源链接。")
    items = row["evidence"]
    _check(isinstance(items, list) and 1 <= len(items) <= len(DIMENSIONS), "每篇需有 1 至 4 条证据。")
    evidence = {}
    for entry in items:
        _check(isinstance(entry, dict) and set(entry) == {"dimension", "claim", "quote"},
               "证据缺少字段或含额外字段。")
        dim = entry["dimension"]
        _check(dim in DIMENSIONS and dim not in evidence, "证据维度无效或重复。")
        evidence[dim] = {"dimension": dim, "claim": _text("结论", entry["claim"], 2000),
                         "quote": _text("引文", entry["quote"], 2000)}
    return {"title": title, "source_id": source_id, "source_url": url,
            "evidence": [evidence[d] for d in DIMENSIONS if d in evidence]}


def material_id(item):
    """Stable after validation, including a consistent order for evidence."""
    return hashlib.sha256(json.dumps(item, sort_keys=True).encode()).hexdigest()


def read_bundle(raw):
    """先校验整包，再由界面一次性更新待审列表。相同内容按规范化字段去重。"""
    _check(len(raw) <= MAX_SIZE, "文件超过 2 MiB，请分批导出。")
    try:
        pack = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_object)
    except (ValueError, RecursionError) as exc:
        raise ValueError("请使用 UTF-8 JSON，检查格式、嵌套深度和重复字段。") from exc
    _check(isinstance(pack, dict) and set(pack) == {"schema", "cases"} and pack["schema"] == SCHEMA,
           "请选择知乎助手导出的待审案例包（zhiweijian.cases.v1）。")
    cases = pack["cases"]
    _check(isinstance(cases, list) and 1 <= len(cases) <= MAX_ITEMS, "每包应有 1 至 50 篇材料。")
    entries = {}
    for position, row in enumerate(cases, 1):
        try:
            item = validate_material(row)
        except ValueError as exc:
            raise ValueError(f"第 {position} 篇材料：{exc}") from exc
        entries[material_id(item)] = item
    return entries


def import_bundle(library, raw):
    """Return the full import scope including items that were already present."""
    incoming = read_bundle(raw)
    new = {key: {"material": value} for key, value in incoming.items() if key not in library}
    _check(len(library) + len(new) <= MAX_ITEMS, "本次会话最多存放 50 篇材料，请先导出并清理。")
    library.update(new)
    return len(new), tuple(incoming)


def add_bundle(library, raw):
    return import_bundle(library, raw)[0]


def receipt(library, scope):
    """A matching hint, never a transferable approval. Omit removed materials."""
    entries = [{"material_id": key, "state": "linked" if "target" in library[key] else "pending"}
               for key in dict.fromkeys(scope) if key in library]
    _check(1 <= len(entries) <= MAX_ITEMS, "所选范围没有可导出的材料。")
    return {"schema": "zhiweijian.receipt.v1", "entries": entries}


def collect_events(curated, library):
    """按事件编号关联。未审核材料和退回待审的材料都不能进入检索。"""
    events = {row["id"]: {**row, "sources": []} for row in curated}
    for entry in library.values():
        if "target" not in entry:
            continue
        target = entry["target"]
        event = events.setdefault(target["id"], {**target, "sources": []})
        event["sources"].append({"material": entry["material"], "note": entry["note"]})
    return list(events.values())


def review(library, key, *, target, note):
    _check("target" not in library[key], "此材料已经审核。")
    # 不嵌入事件现有关联，避免多篇材料相互复制。
    fields = ("id", "date", "name", "province", "category")
    data = {field: _text(field, target[field], 300) for field in fields}
    data["date"] = date.fromisoformat(data["date"]).isoformat()
    note = _text("审核说明", note, 300)
    library[key] = {"material": library[key]["material"], "target": data, "note": note}


def search(events, query="", *, province=None, category=None, start=None, end=None, linked=False):
    if start and end:
        _check(start <= end, "开始日期不能晚于结束日期。")
    words = query.casefold().split()
    matches = []
    for event in events:
        if province and event["province"] != province or category and event["category"] != category:
            continue
        if start and event["date"] < start or end and event["date"] > end:
            continue
        if linked and not event["sources"]:
            continue
        if words:
            fields = [event.get(k) or "" for k in ("id", "date", "name", "province", "category",
                                                  "subtype", "source", "source_url")]
            for source in event["sources"]:
                item = source["material"]
                fields.extend([item["title"], item["source_id"], item["source_url"], source["note"]])
                for entry in item["evidence"]:
                    fields.extend(entry.values())
            haystack = " ".join(fields).casefold()
            if not all(word in haystack for word in words):
                continue
        matches.append(event)
    return sorted(matches, key=lambda e: (e["date"], e["id"]))


# 固定检索条件和预期顺序。来源不同的编纂记录不等同于独立的灾害次数。
SCENARIOS = (
    ("舟曲 · 同日不同出处", dict(query="舟曲", province="甘肃", start="2010-08-08", end="2010-08-08"),
     ["hw-045", "hw-068"]),
    ("四川 · 地震时间顺序", dict(query="地震", province="四川", start="2017-01-01", end="2022-12-31"),
     ["hw-037", "hw-038", "hw-042"]),
    ("杜苏芮 · 跨省过程", dict(query="杜苏芮", category="气象灾害", start="2023-07-28", end="2023-07-29"),
     ["hw-013", "hw-008"]),
    ("积石山 · 截止日之前", dict(query="积石山", end="2023-12-17"), []),
)


def replay(curated):
    """用当前检索逻辑回放已知记录，不依赖网络、当前会话或模型。"""
    events = collect_events(curated, {})
    results = []
    for name, filters, expected in SCENARIOS:
        rows = search(events, **filters)
        actual = [e["id"] for e in rows]
        sources = [e.get("source_url") for e in rows]
        results.append({"name": name, "filters": filters, "expected": expected,
                        "actual": actual, "sources": sources,
                        "passed": actual == expected and all(sources)})
    return results
