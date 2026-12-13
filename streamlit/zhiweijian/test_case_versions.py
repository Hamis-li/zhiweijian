"""Round-trip, integrity and review permission checks using only synthetic materials."""
import json
import unittest
from copy import deepcopy
from unittest.mock import patch

from case_review import add_bundle, collect_events, review
from case_versions import VERSION_BYTES, combine, compare, decode_version, encode_version
from disaster_history import load_events
from test_case_review import ARTICLE, pack


class ReviewVersionTests(unittest.TestCase):
    def setUp(self):
        self.known = load_events()
        self.current = {}
        add_bundle(self.current, pack(ARTICLE, {**ARTICLE, "title": "演练乙"},
                                      {**ARTICLE, "title": "演练丙"}, {**ARTICLE, "title": "待审"}))
        self.first, self.second, self.third, self.fourth = self.current
        new = {"id": "session-" + "f" * 32, "name": "虚构记录", "date": "2020-02-29",
               "category": "其他", "province": "示例地区"}
        for key, target in [(self.first, self.known[0]), (self.second, new), (self.third, new)]:
            review(self.current, key, target=target, note="已核实样例")
        self.content = encode_version(self.current)

    def test_restore_preserves_grouping_and_pending(self):
        restored = decode_version(self.content, self.known)
        self.assertEqual(restored, self.current)
        self.assertFalse(compare(self.current, restored))
        self.assertNotIn("target", restored[self.fourth])
        self.assertEqual(len(collect_events(self.known, restored)[-1]["sources"]), 2)
        self.assertEqual(collect_events(self.known, restored)[0]["source"], self.known[0]["source"])

    def test_pending_only_salvages_material_after_catalog_change(self):
        with self.assertRaises(ValueError):
            decode_version(self.content, self.known[1:])
        pending = decode_version(self.content, self.known[1:], pending_only=True)
        self.assertEqual(set(pending), set(self.current))
        self.assertFalse(collect_events([], pending))
        self.assertEqual(len(compare(self.current, pending)), 3)

    def test_append_never_overwrites_current_review_or_reinstates_withdrawal(self):
        active = deepcopy(self.current)
        active[self.first] = {"material": active[self.first]["material"]}
        active[self.second]["note"] = "更正说明"
        del active[self.third]
        add_bundle(active, pack({**ARTICLE, "title": "本地新增"}))
        before = deepcopy(active)
        appended = combine(active, self.current)
        self.assertEqual(active, before)
        self.assertEqual(len(appended), 5)
        self.assertNotIn("target", appended[self.first])
        self.assertEqual(appended[self.second]["note"], "更正说明")
        self.assertEqual(len(compare(active, appended)), 1)
        replaced = combine(active, self.current, replace=True)
        self.assertEqual(replaced, self.current)
        self.assertCountEqual([r["变更"] for r in compare(active, replaced)], ["变更", "变更", "新增", "移除"])

    def test_append_rejects_inconsistent_new_event_details_and_overflow(self):
        active = {self.second: deepcopy(self.current[self.second])}
        active[self.second]["target"]["name"] = "同编号的另一个事件"
        with self.assertRaisesRegex(ValueError, "冲突"):
            combine(active, self.current)
        with self.assertRaisesRegex(ValueError, "50"):
            combine({str(k): {} for k in range(47)}, self.current)

    def test_category_only_change_is_visible_before_replacement(self):
        revised = deepcopy(self.current)
        for key in (self.second, self.third):
            revised[key]["target"]["category"] = "气象灾害"
        changes = compare(self.current, revised)
        self.assertEqual(len(changes), 2)
        for change in changes:
            self.assertIn("其他", change["当前"])
            self.assertIn("气象灾害", change["恢复后"])

    def test_malformed_backups_do_not_bypass_validation(self):
        for invalid in (None, "", "{" * 5000, self.content + "suffix", "\ud800",
                        self.content.replace('"schema":', '"schema":1,"schema":'),
                        self.content.replace("review.v1", "timeline.v1"),
                        self.content.replace("https://www.zhihu.com/question/101", "javascript:run()"),
                        self.content.replace("已核实样例", "  "), "a" * (VERSION_BYTES + 1)):
            with self.assertRaises(ValueError):
                decode_version(invalid, self.known)
        with patch("case_versions.VERSION_BYTES", 10), self.assertRaises(ValueError):
            encode_version(self.current)

    def test_invalid_new_targets_and_catalog_impersonation(self):
        for pos, fields in [(0, {"province": "其他"}), (0, {"id": {}}), (1, {"date": "2020-02-31"}),
                            (1, {"date": "1870-01-01"}), (1, {"id": "session-invalid"}),
                            (1, {"category": "未验证"}), (1, {"source_url": "https://example.com"}),
                            (2, {"name": "同编号内容冲突"})]:
            data = json.loads(self.content)
            data["entries"][pos]["target"].update(fields)
            with self.assertRaises(ValueError):
                decode_version(json.dumps(data), self.known)
        for row in (self.current[self.first], {"material": ARTICLE, "reviewed": True}, []):
            data = json.loads(self.content)
            data["entries"].append(row)
            with self.assertRaises(ValueError):
                decode_version(json.dumps(data), self.known)
