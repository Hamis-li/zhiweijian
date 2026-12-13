"""Explicit review snapshots. No database shared by app visitors."""
import json
import re
from datetime import date

from case_review import MAX_ITEMS, _check, _object, _text, material_id, review, validate_material
from disaster_history import CATEGORIES

VERSION_SCHEMA = "zhiweijian.review.v1"
# 50 fully populated materials, potentially from several separate imports.
VERSION_BYTES = 8 * 1024 * 1024
TARGET_FIELDS = ("id", "date", "province", "name", "category")


def encode_version(library):
    content = json.dumps({"schema": VERSION_SCHEMA, "entries": list(library.values())},
                         ensure_ascii=False, separators=(",", ":"))
    _check(len(content.encode()) <= VERSION_BYTES, "版本过大，请分批保存。")
    return content


def _target(row, known):
    _check(isinstance(row, dict) and set(row) == set(TARGET_FIELDS), "关联事件字段有误。")
    ref = _text("事件编号", row["id"], 64)
    if ref in known:
        _check(row == known[ref], "同一事件编号对应的内容有变动，请仅导入待审材料。")
        return known[ref]
    _check(re.fullmatch(r"session-[a-f0-9]{32}", ref), "找不到对应的编纂记录。")
    target = {field: _text(field, row[field], limit) for field, limit in
              zip(TARGET_FIELDS, (64, 10, 40, 120, 40))}
    when = date.fromisoformat(target["date"])
    _check(when.isoformat() == target["date"] and date(1900, 1, 1) <= when <= date.today(),
           "案例日期无效。")
    _check(target["category"] in (*CATEGORIES, "其他"), "案例分类无效。")
    known[ref] = target
    return target


def decode_version(content, curated, *, pending_only=False):
    """Prepare a preview without modifying live data."""
    _check(isinstance(content, str) and len(content) <= VERSION_BYTES, "版本格式或大小有误。")
    try:
        _check(len(content.encode()) <= VERSION_BYTES, "版本过大。")
        data = json.loads(content, object_pairs_hook=_object)
    except (ValueError, RecursionError) as exc:
        raise ValueError("审核版本文件损坏或存在重复字段。") from exc
    _check(isinstance(data, dict) and set(data) == {"schema", "entries"}
           and data["schema"] == VERSION_SCHEMA, "请选择知危鉴保存的审核版本。")
    entries = data["entries"]
    _check(isinstance(entries, list) and 1 <= len(entries) <= MAX_ITEMS, "审核版本应有 1 至 50 篇材料。")
    known = {row["id"]: {k: row[k] for k in TARGET_FIELDS} for row in curated}
    result = {}
    for index, entry in enumerate(entries, 1):
        try:
            _check(isinstance(entry, dict) and set(entry) in ({"material"}, {"material", "target", "note"}),
                   "审核材料字段有误。")
            material = validate_material(entry["material"])
            key = material_id(material)
            _check(key not in result, "版本中存在重复材料。")
            result[key] = {"material": material}
            if "target" in entry and not pending_only:
                target = _target(entry["target"], known)
                review(result, key, target=target, note=entry["note"])
        except ValueError as exc:
            raise ValueError(f"第 {index} 篇材料校验失败，{exc}") from exc
    return result


def combine(current, restored, *, replace=False):
    """Append by default, preserving current decisions including withdrawals."""
    if replace:
        return restored.copy()
    combined = {**current, **{k: v for k, v in restored.items() if k not in current}}
    _check(len(combined) <= MAX_ITEMS, "合并后超过 50 篇。请先备份，或改为替换。")
    targets = {}
    for entry in combined.values():
        if "target" in entry:
            event = entry["target"]
            _check(targets.setdefault(event["id"], event) == event, "事件编号冲突，无法合并此版本。")
    return combined


def compare(current, proposed):
    def state(item):
        if not item:
            return "无"
        if "target" not in item:
            return "待审"
        event = item["target"]
        return (f'{event["date"]} · {event["province"]} · {event["category"]} · '
                f'{event["name"]} ({event["id"]})')

    changes = []
    for key in dict.fromkeys([*current, *proposed]):
        before, after = current.get(key), proposed.get(key)
        if before == after:
            continue
        changes.append({"材料": (after or before)["material"]["title"], "编号": key[:10],
                        "变更": "新增" if not before else "移除" if not after else "变更",
                        "当前": state(before), "恢复后": state(after),
                        "原说明": (before or {}).get("note", ""), "新说明": (after or {}).get("note", "")})
    return changes
