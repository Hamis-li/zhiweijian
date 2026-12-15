"""待审材料与回放测试，仅需标准库。仓库根目录运行
python -m unittest discover -s streamlit/zhiweijian -p test_case_review.py
"""
from copy import deepcopy
import json
import unittest

from case_review import add_bundle, collect_events, import_bundle, read_bundle, receipt, replay, review, search
from disaster_history import load_events


# 与知乎案例萃取助手的导出样例保持一致，独立验证交换格式。
ARTICLE = {
    "title": "回放样例",
    "source_id": "101",
    "source_url": "https://www.zhihu.com/question/101",
    "evidence": [{"dimension": "事件概况", "claim": "记录降雨", "quote": "记录了降雨"}],
}
EVENT = {"id": "example", "date": "2022-09-05", "name": "模拟降雨事件",
         "province": "四川", "category": "气象灾害"}


def pack(*rows):
    data = {"schema": "zhiweijian.cases.v1", "cases": rows}
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


class CaseReviewTests(unittest.TestCase):
    def test_progress_round_trip_and_revocation(self):
        library = {}
        other = {**ARTICLE, "title": "不同批次"}
        add_bundle(library, pack(other, ARTICLE))
        outside, original = library
        review(library, original, target=EVENT, note="仅限本人的审核说明")
        count, batch = import_bundle(library, pack(ARTICLE, ARTICLE, {**ARTICLE, "title": "新材料"}))
        self.assertEqual(count, 1)
        self.assertEqual(len(batch), 2)
        progress = receipt(library, batch)
        self.assertEqual(progress, {"schema": "zhiweijian.receipt.v1", "entries": [
            {"material_id": original, "state": "linked"}, {"material_id": batch[1], "state": "pending"}]})
        self.assertNotIn(outside, str(progress))
        self.assertNotIn("审核说明", str(progress))
        library[original] = {"material": ARTICLE}
        del library[batch[1]]
        self.assertEqual(receipt(library, batch)["entries"], [{"material_id": original, "state": "pending"}])
        with self.assertRaises(ValueError):
            receipt(library, [])
        with self.assertRaises(ValueError):
            read_bundle(json.dumps(progress).encode())

    def test_utf8_export_and_size_limits(self):
        raw = pack(ARTICLE)
        limit = 2 * 1024 * 1024
        for valid in (raw, b"\xef\xbb\xbf" + raw, raw.ljust(limit)):
            self.assertEqual(list(read_bundle(valid).values()), [ARTICLE])
        for invalid in (raw.ljust(limit + 1), b"\xff", pack(), pack(*([ARTICLE] * 51)),
                        raw.replace(b"cases.v1", b"cases.v2"),
                        raw.replace(b'"claim":', b'"claim":"ignored","claim":'),
                        raw.replace(b'"cases":', b'"reviewed":true,"cases":')):
            with self.assertRaises(ValueError):
                read_bundle(invalid)

    def test_invalid_second_row_rejects_whole_package_and_preserves_review(self):
        library = {}
        add_bundle(library, pack(ARTICLE))
        review(library, next(iter(library)), target=EVENT, note="已核对样例")
        before = deepcopy(library)
        point = ARTICLE["evidence"][0]
        for invalid in (
            {"title": " "}, {"title": "字" * 301}, {"source_id": 123}, {"source_id": "a" * 129},
            {"reviewed": True}, {"source_url": "javascript:alert(1)"},
            {"source_url": "https://user:pass@example.com"}, {"source_url": "https://example.com:99999"},
            {"source_url": "https://a/" + "x" * 2040}, {"evidence": []}, {"evidence": [point, point]},
            {"evidence": [{**point, "dimension": "其他"}]}, {"evidence": [{**point, "quote": ""}]},
            {"evidence": [{**point, "claim": "字" * 2001}]}, {"evidence": [{**point, "note": "附注"}]},
        ):
            raw = pack({**ARTICLE, "title": "本应可导入"}, {**ARTICLE, **invalid})
            with self.subTest(field=next(iter(invalid))), self.assertRaises(ValueError):
                add_bundle(library, raw)
            self.assertEqual(library, before)

    def test_semantic_field_order_and_reimport_keep_reviewed_state(self):
        risk = {"dimension": "风险因素", "claim": "模拟风险", "quote": "样例风险"}
        row = {**ARTICLE, "evidence": [risk, *ARTICLE["evidence"]]}
        reordered = {**row, "title": " 回放样例 ", "evidence": list(reversed(row["evidence"]))}
        library = {}
        self.assertEqual(add_bundle(library, pack(row, reordered)), 1)
        key = next(iter(library))
        review(library, key, target=EVENT, note="人工说明")
        before = deepcopy(library)
        self.assertEqual(add_bundle(library, pack(reordered)), 0)
        with self.assertRaises(ValueError):
            review(library, key, target=EVENT, note="覆盖旧说明")
        self.assertEqual(library, before)

    def test_session_limit_counts_only_new_materials(self):
        library = {}
        first = [{**ARTICLE, "title": str(n)} for n in range(49)]
        self.assertEqual(add_bundle(library, pack(*first)), 49)
        with self.assertRaises(ValueError):
            add_bundle(library, pack(ARTICLE, {**ARTICLE, "title": "第二篇"}))
        self.assertEqual(len(library), 49)
        self.assertEqual(add_bundle(library, pack(ARTICLE, *first)), 1)
        self.assertEqual(len(library), 50)

    def test_pending_and_withdrawn_sources_do_not_appear_in_search(self):
        library = {}
        other = {**ARTICLE, "source_id": "202", "source_url": "https://www.zhihu.com/question/202",
                 "title": "另一出处"}
        self.assertEqual(add_bundle(library, pack(ARTICLE, other)), 2)
        first, second = library
        self.assertEqual(search(collect_events([EVENT], library), "回放样例"), [])
        with self.assertRaises(ValueError):
            review(library, first, target=EVENT, note="   ")
        self.assertEqual(collect_events([], library), [])
        review(library, first, target=EVENT, note="核对记录 A")
        events = collect_events([EVENT], library)
        self.assertEqual(search(events, "四川 ZHIHU 回放样例 记录了降雨", linked=True), events)
        self.assertEqual(search(events, "另一出处"), [])
        review(library, second, target=events[0], note="核对记录 B")
        self.assertNotIn("sources", library[second]["target"])
        linked = collect_events([EVENT], library)
        self.assertEqual(len(linked), 1)
        self.assertEqual(len(linked[0]["sources"]), 2)
        self.assertEqual(search(linked, "另一出处 记录降雨"), linked)
        self.assertNotIn("sources", EVENT)
        library[first] = {"material": library[first]["material"]}
        withdrawn = collect_events([EVENT], library)
        self.assertEqual(search(withdrawn, "回放样例"), [])
        self.assertEqual(len(withdrawn[0]["sources"]), 1)

    def test_search_dates_are_inclusive_and_distinct_records_do_not_collapse(self):
        events = collect_events(reversed(load_events()), {})
        day = "2010-08-08"
        hits = search(events, "舟曲", province="甘肃", start=day, end=day)
        self.assertEqual([e["id"] for e in hits], ["hw-045", "hw-068"])
        self.assertEqual(len({e["source_url"] for e in hits}), 2)
        self.assertEqual(search(hits, end="2010-08-07"), [])
        self.assertEqual(search(hits, start="2010-08-09"), [])
        self.assertEqual(search(hits, category="气象灾害"), [])
        self.assertEqual(search(hits, linked=True), [])
        with self.assertRaises(ValueError):
            search(events, start="2010-08-09", end=day)

    def test_replay_detects_missing_record_missing_source_and_false_positive(self):
        curated = load_events()
        baseline = replay(curated)
        self.assertTrue(all(result["passed"] for result in baseline))
        self.assertTrue(any(r["expected"] == [] and r["actual"] == [] for r in baseline))
        modified = []
        for item in curated:
            if item["id"] == "hw-045":
                continue
            if item["id"] == "hw-042":
                item = {**item, "source_url": ""}
            if item["id"] == "hw-043":
                item = {**item, "date": "2023-12-17"}
            modified.append(item)
        failed = [r for r in replay(modified) if not r["passed"]]
        self.assertTrue(any(r["actual"] == ["hw-068"] for r in failed))
        self.assertTrue(any(r["actual"] == r["expected"] and "hw-042" in r["actual"] for r in failed))
        self.assertTrue(any(r["expected"] == [] and r["actual"] == ["hw-043"] for r in failed))
        self.assertEqual(replay(curated), baseline)
