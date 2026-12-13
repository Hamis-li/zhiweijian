"""Offline checks for candidate evidence, ambiguity, and review boundaries."""
from copy import deepcopy
import unittest

from case_candidates import suggest_targets
from case_review import collect_events, material_id, review, validate_material
from disaster_history import load_events


def article(title, quote="另有报道。", *, claim="待核实"):
    return validate_material({
        "title": title, "source_id": "", "source_url": "",
        "evidence": [{"dimension": "事件概况", "claim": claim, "quote": quote}],
    })


def ids(hints):
    return [hint["id"] for hint in hints]


class CandidateTests(unittest.TestCase):
    def setUp(self):
        self.catalog = load_events()
        self.events = collect_events(self.catalog, {})

    def test_preserves_both_publications_and_explains_the_signals(self):
        item = article("灾害记录", "2010年8月8日，甘肃省舟曲县发生特大山洪泥石流。")
        before = deepcopy((item, self.events))
        hints = suggest_targets(item, self.events)
        self.assertEqual(ids(hints), ["hw-045", "hw-068"])
        self.assertEqual(hints, suggest_targets(item, self.events[::-1]))
        self.assertEqual(suggest_targets(item, self.events, 1), hints[:1])
        self.assertFalse(suggest_targets(item, self.events, 0))
        self.assertFalse(suggest_targets(item, self.events, -1))
        self.assertEqual(before, (item, self.events))
        for hint in hints:
            self.assertEqual(set(hint), {"id", "reasons", "conflicts"})
            self.assertIn("舟曲", "".join(hint["reasons"]))
            self.assertIn("2010-08-08", "".join(hint["reasons"]))
            self.assertEqual(hint["conflicts"], [])

    def test_named_storm_preserves_cross_province_records_then_narrows(self):
        self.assertEqual(ids(suggest_targets(article("台风“杜苏芮”过程"), self.events)), ["hw-013", "hw-008"])
        for quote, expected in [
            ("2023年7月28日，台风在福建晋江登陆。", ["hw-013"]),
            ("２０２３／０７／２９，残余环流影响河北。", ["hw-008"]),
            ("晋江登陆点附近。", ["hw-013"]),
            ("2023-07-30，残余环流影响福建。", []),
            ("2023-07-29，台风在福建晋江登陆。", []),
            ("在湛江登陆。", []),
        ]:
            with self.subTest(quote=quote):
                self.assertEqual(ids(suggest_targets(article("台风杜苏芮", quote), self.events)), expected)
        self.assertEqual(ids(suggest_targets(article("台风山竹"), self.events)), ["hw-010", "hw-069"])
        self.assertFalse(suggest_targets(article("烟花、彩虹和山竹"), self.events))
        self.assertFalse(suggest_targets(article("台风过后看到彩虹"), self.events))
        self.assertFalse(suggest_targets(article("2023年6月台风杜苏芮"), self.events))

    def test_title_and_quote_need_one_matching_day_to_bridge_fields(self):
        item = article("甘肃舟曲救援回顾", "2010年8月8日发生特大泥石流。")
        self.assertEqual(ids(suggest_targets(item, reversed(self.events))), ["hw-045", "hw-068"])
        item["evidence"][0]["quote"] = "发生特大泥石流。"
        self.assertFalse(suggest_targets(item, self.events))
        item["title"] = "救援回顾"
        item["evidence"].append({"quote": "2010年8月8日，甘肃舟曲。"})
        self.assertFalse(suggest_targets(item, self.events))

    def test_no_suggestions_from_generic_terms_or_unsupported_signals(self):
        for title in ["四川", "2022-09-05", "2022年9月5日四川地震", "甘肃特大泥石流",
                      "舟曲旅游", "舟曲交通。另据报道发生泥石流。", "舟曲地震", "全国灾害通报"]:
            with self.subTest(title=title):
                item = article(title, claim="2010年8月8日甘肃舟曲发生特大泥石流。")
                item.update(source_id="hw-045", source_url="https://example.org/舟曲泥石流")
                self.assertFalse(suggest_targets(item, self.events))

    def test_place_hazard_date_aliases_and_conflicts(self):
        for title, expected in [
            ("泸定县地震", ["hw-042"]),
            ("2022.09.05 四川泸定县发生6.8级地震", ["hw-042"]),
            ("2019年泸定地震", []), ("2021泸定地震", []),
            ("2022年9月6日四川泸定地震", []), ("9月7日泸定地震", []),
            ("甘肃省泸定地震", []), ("上海市长宁区地震", []),
            ("泸定4.0级地震", []), ("郑州市强降雨", ["hw-007"]),
            ("北京7·21暴雨", ["hw-002"]), ("北京暴雨", []),
            ("北京7月20日暴雨", []),
        ]:
            with self.subTest(title=title):
                self.assertEqual(ids(suggest_targets(article(title), self.events)), expected)

    def test_requests_context_for_multiple_dates_or_areas_and_exercises(self):
        for quote in ("2010年8月8日至2010年8月10日", "四川、甘肃救援队", "模拟演练", "2010年2月30日"):
            with self.subTest(quote=quote):
                hints = suggest_targets(article("舟曲泥石流", quote), self.events)
                self.assertTrue(hints)
                self.assertTrue(all(h["conflicts"] for h in hints))

    def test_linked_quote_only_while_association_is_active(self):
        quote = "现场两座临时安置点连夜接收了三百二十一人。"
        linked = article("第一份报告", quote)
        item = article("另一个来源", quote)
        key = material_id(linked)
        library = {key: {"material": linked}}
        self.assertFalse(suggest_targets(item, collect_events(self.catalog, library)))
        review(library, key, target=self.catalog[0], note="演练记录")
        events = collect_events(self.catalog, library)
        hints = suggest_targets(item, events)
        self.assertEqual(ids(hints), [self.catalog[0]["id"]])
        self.assertIn("引文", "".join(hints[0]["reasons"]))
        self.assertTrue(hints[0]["conflicts"])
        self.assertFalse(suggest_targets(article("2023年", quote), events))
        self.assertFalse(suggest_targets(article("其他", claim=quote), events))
        library[key] = {"material": linked}
        self.assertFalse(suggest_targets(item, collect_events(self.catalog, library)))

    def test_shared_generic_advice_is_not_an_event(self):
        for quote in ("注意安全", "请大家提高警惕并持续关注有关部门发布的最新消息。"):
            linked = article("第一份材料", quote)
            incoming = article("第二份材料", quote)
            event = {**self.catalog[0], "sources": [{"material": linked, "note": "已核对"}]}
            self.assertFalse(suggest_targets(incoming, [event]))

    def test_manually_reviewed_events_without_catalogue_subtypes(self):
        event = {"id": "session-demo", "name": "青禾社区暴雨演练", "province": "示例地区",
                 "category": "气象灾害", "date": "2025-06-01", "sources": []}
        for title in ("青禾社区暴雨演练第二份记录", "青禾社区应对强降水"):
            self.assertEqual(ids(suggest_targets(article(title), [event])), ["session-demo"])
        unrelated = {**event, "name": "甘肃特大暴雨", "province": "甘肃"}
        self.assertFalse(suggest_targets(article("甘肃特大暴雨"), [unrelated]))


if __name__ == "__main__":
    unittest.main()
