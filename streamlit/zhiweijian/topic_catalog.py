"""Public evidence for the topic builder. No review state or raw article bodies."""
import json
from pathlib import Path

from disaster_history import load_events
from dossiers import DOSSIERS
from watch_sources import APP, UPDATES

# Optional place/date anchors improve recognition of abbreviated names. Search
# does not depend on an event being listed here. Report dates are NOT event dates.
EXTRA_EVENTS = (
    ("changsha", "湖南长沙居民自建房倒塌", "2022-04-29", "长沙 自建房 倒塌",
     "长沙429 长沙楼房倒塌 长沙房屋倒塌 望城自建房 湖南长沙自建房 长沙坍塌"),
    ("xinyu", "江西新余佳乐苑临街店铺火灾", "2024-01-24", "新余 火灾",
     "新余124 佳乐苑火灾 江西新余火灾 新余店铺火灾"),
    ("meida", "广东梅大高速茶阳路段塌方灾害", "2024-05-01", "梅大高速 塌方",
     "广东梅州高速塌方 梅大高速51 茶阳路段塌方 梅大高速坍塌"),
    ("wenchuan", "四川汶川 5·12 地震", "2008-05-12", "汶川地震",
     "汶川大地震 汶川512 512大地震 四川汶川地震 512地震 映秀地震"),
    ("changfeng", "北京丰台长峰医院火灾", "2023-04-18", "长峰医院 火灾",
     "北京长峰医院 北京418火灾 长峰医院418"),
    ("huining", "甘肃会宁 5.8 级地震", "2026-12-14", "会宁 地震",
     "白银会宁地震 会宁地震 甘肃会宁地震 会宁1214地震"),
)

# Date, type, source, short index label, original URL, reading note.
# Keep one publicly attributable source per row. Media remain on the original site.
REFERENCES = {
    "changsha": (
        ("2022-04-29", "图集", "中国新闻网", "长沙自建房倒塌当夜的搜救现场",
         "https://www.chinanews.com.cn/tp/hd2011/2022/04-29/1028680.shtml",
         "从事发当晚的图注核对搜救位置，当时的营救进度只能代表拍摄时点。"),
        ("2022-04-30", "官方通报", "应急管理部", "长沙居民自建房倒塌后的救援和隐患排查",
         "https://www.mem.gov.cn/xw/yjyw/202204/t20220430_412826.shtml",
         "这份早期材料记录现场处置和排查安排，事故认定见后续调查。"),
        ("2022-05-02", "报道", "央视网", "长沙居民自建房倒塌事故核心现场救援直击",
         "https://news.cctv.com/2022/05/02/ARTIgao3iyuW9yKI38OncE2D220502.shtml",
         "从报道中的时间顺序追踪搜寻、定位与营救过程。"),
        ("2022-05-06", "视频", "央视网", "国务院成立长沙自建房倒塌事故调查组",
         "https://tv.cctv.com/2022/05/06/VIDET2yt9mENMiX8Wv5qGjaw220506.shtml", ""),
        ("2023-05-21", "官方通报", "应急管理部", "长沙“4·29”自建房倒塌事故调查报告公布",
         "https://www.mem.gov.cn/xw/bndt/202305/t20230521_451393.shtml",
         "对读当时的现场报道、次年公布的调查报告和之后发布的整改评估。"),
    ),
    "xinyu": (
        ("2024-01-24", "报道", "中国新闻网", "新余火灾现场救援工作结束",
         "https://www.chinanews.com.cn/sh/2024/01-24/10152303.shtml", ""),
        ("2024-01-25", "图集", "中国新闻网", "新余店铺火灾后的救援现场",
         "https://www.chinanews.com.cn/tp/hd2011/2024/01-25/1095111.shtml",
         "拍摄时间、现场位置以每张照片的图注为准。"),
        ("2024-09-21", "官方通报", "应急管理部", "佳乐苑火灾事故调查报告公布",
         "https://www.mem.gov.cn/xw/bndt/202409/t20240921_501982.shtml",
         "核查原因时，区分事发初期的通报和调查组最终认定。"),
    ),
    "meida": (
        ("2024-05-01", "报道", "新华网", "梅大高速大埔往福建方向发生路面坍塌",
         "https://www.news.cn/local/20240501/e4dfad8f30b04081ba8ed954052cc604/c.html",
         "事发当天的报道给出路段和行车方向，救援与统计仍在进行。"),
        ("2024-05-02", "图集", "中国新闻网", "航拍广东梅大高速塌方救援现场",
         "https://www.chinanews.com.cn/tp/hd2011/2024/05-02/1105884.shtml",
         "结合路面、边坡和作业区域辨认受影响路段。照片本身不能确定塌方原因。"),
        ("2025-01-22", "报道", "中国新闻网", "梅大高速茶阳路段塌方灾害调查评估报告公布",
         "https://www.chinanews.com.cn/sh/2025/01-22/10358078.shtml", ""),
        ("2025-01-22", "调查报告", "广东省政府调查评估组", "梅大高速茶阳路段“5·1”塌方灾害调查评估报告",
         "https://www.gd.gov.cn/attachment/0/571/571268/4659608.pdf",
         "日期按报告公布消息标注。打开广东省政府发布的 PDF 查阅调查评估组结论。"),
    ),
    "wenchuan": (
        ("2011-05-28", "官方通报", "中国驻圭亚那大使馆", "汶川地震灾后三周年恢复重建成果",
         "https://gy.china-embassy.gov.cn/xwfw/201105/t20110528_4332516.htm", ""),
        ("2025-07-19", "图集", "新华社", "回看汶川地震后的首批新闻照片",
         "https://www.news.cn/politics/20250719/dbdf0bbe7e024d9d8167862a44e9eefe/c.html",
         "这篇回顾报道包含 2008 年拍摄的照片。页面日期是回顾报道的发布时间。"),
    ),
    "hw-015": (
        ("2024-09-06", "官方通报", "应急管理部", "针对台风“摩羯”对海南的影响启动救灾应急响应",
         "https://www.mem.gov.cn/xw/yjglbgzdt/202409/t20240906_500220.shtml", ""),
        ("2024-09-07", "图集", "中国新闻网", "超强台风“摩羯”影响海南文昌",
         "https://www.chinanews.com.cn/tp/hd2011/2024/09-07/1121572.shtml", ""),
    ),
    "hw-037": (
        ("2017-08-08", "官方通报", "湖南省地震局", "九寨沟地震后中国地震局启动应急响应",
         "https://www.hundzj.gov.cn/c101284/c101285/c101289/201708/t20170808_51000d42-6c3e-4979-a873-a1a350ae4e08.html", ""),
    ),
    "hw-007": (
        ("2021-07-21", "图集", "新华社", "郑州东站候车厅的雨中现场",
         "https://www.news.cn/photo/2021-07/21/c_1127676227.htm",
         "影像拍摄于 7 月 20 日，图集在次日发布。"),
    ),
}

# Search expressions for multi-location events and names with ordinal numbers.
QUERIES = {
    "hw-002": "北京 721 暴雨", "hw-007": "郑州 暴雨", "hw-008": "京津冀 暴雨",
    "hw-010": "台风 山竹", "hw-013": "台风 杜苏芮", "hw-015": "台风 摩羯",
    "hw-037": "九寨沟 地震", "hw-042": "泸定 地震", "hw-043": "积石山 地震",
    "hw-045": "舟曲 泥石流", "hw-046": "深圳 光明 滑坡", "hw-067": "门头沟 山洪",
}
ALIASES = {"hw-007": "郑州720 河南郑州暴雨 河南720暴雨 郑州暴雨 郑州洪水",
           "hw-015": "海南摩羯 摩羯台风", "hw-002": "北京721 北京721暴雨",
           "hw-010": "山竹台风 香港山竹", "hw-013": "杜苏芮台风",
           "hw-045": "舟曲山洪 舟曲泥石流", "hw-043": "积石山地震 甘肃积石山地震"}


def reference(date, kind, publisher, title, url, note="", *, basis="发布时间", origin="站内资料"):
    return dict(date=date, kind=kind, publisher=publisher, title=title, url=url, note=note,
                basis=basis, origin=origin)


def _sources(book):
    rows = []
    for idx, r in enumerate(book["sources"]):
        note = next((e["text"] for e in book["timeline"] if e["source"] == idx), "")
        kind = "调查报告" if r["url"].endswith(".pdf") and "调查报告" in r["title"] else "专题出处"
        rows.append(reference(r["date"], kind, r["publisher"], r["title"], r["url"], note))
    return rows


def catalog():
    """Build the same static index in both editions from the public catalogues."""
    books = {id_: b for b in DOSSIERS for id_ in b["event_ids"]}
    events = {}
    for record in load_events():
        ident = record["id"]
        book = books.get(ident)
        key = book["event_ids"][0] if book and book["key"] != "doksuri-2023" else ident
        if key in events:
            events[key]["aliases"] += [record["name"], ident]
            continue
        events[key] = dict(id=key, name=record["name"], date=record["date"],
                           province=record.get("province", ""), query=QUERIES.get(key, ""),
                           aliases=ALIASES.get(key, "").split() + [key],
                           book=book["key"] if book else "", rows=_sources(book) if book else [])
    for ident, name, date, query, aliases in EXTRA_EVENTS:
        events[ident] = dict(id=ident, name=name, date=date, province="", query=query,
                             aliases=aliases.split(), rows=[], book="")
    for ident, rows in REFERENCES.items():
        events[ident]["rows"].extend(reference(*r) for r in rows)
    for date, kind, title, agency, note, url in UPDATES:
        group = kind if kind in ("图集", "视频") else "官方通报" if agency in ("应急管理部", "甘肃省地震局") else "报道"
        events["huining"]["rows"].append(reference(date, group, agency, title, url, note))
    reports = json.loads(Path(__file__).with_name("topic_reports.json").read_text(encoding="utf-8"))
    return {"events": list(events.values()), "app": APP,
            "reports": [reference(d, "评估报告" if "评估报告" in t else "调查报告",
                                  "应急管理部", t, url, basis="目录日期", origin="目录存档")
                        for d, t, url in reports]}
