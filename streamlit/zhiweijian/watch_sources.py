"""Dated public evidence, kept independent of the network and personal cases."""
from urllib.parse import urlencode

OBS = "https://www.news.cn/politics/20261214/4a6b51a8da554b37ae96e644cf9299b7/c.html"
USGS = "https://earthquake.usgs.gov/earthquakes/eventpage/us7000u61t/"
GALLERY = "https://www.news.cn/politics/20261215/2212cf89a2fe44ca956d9df29a98130b/c.html"
AERIAL = "https://www.gs.chinanews.com.cn/news/2026/12-15/398898.shtml"
EXTRACTOR = "https://zhihu-disaster-case-extractor-kqojwnlr7fdrzhesgew7ma.streamlit.app/?mode=reports&event="
APP = "https://zhiweijian-4htwmwawbylnwo4jdnfuvn.streamlit.app/"
FEEDS = {
    "mem": ("应急管理部 · 工作动态", "https://www.mem.gov.cn/xw/yjglbgzdt/"),
    "gs": ("甘肃省地震局", "https://www.gsdzj.gov.cn/"),
    "news": ("中新网甘肃 · 本地报道", "https://www.gs.chinanews.com.cn/"),
    "reports": ("应急管理部 · 调查报告", "https://www.mem.gov.cn/gk/sgcc/tbzdsgdcbg/"),
}

# Publication times and reporting cutoffs serve different purposes. All times Beijing.
UPDATES = (
    ("2026-12-16 01:39", "视频", "从伤员救治到安置点保障", "央视网",
     "这段报道回顾 14 日夜间至 15 日的医疗救治、人员安置和设施修复。16 日凌晨是报道发布时间，所述进展发生在此前。",
     "https://news.cctv.com/2026/12/16/ARTIWtxkBP96ZxK0Og8xrLVx261215.shtml"),
    ("2026-12-15 22:18", "图集", "从空中看柳家岔村安置点", "中新网甘肃",
     "中新社记者李亚龙 15 日拍摄的航拍照片记录了会宁县老君坡镇柳家岔村的帐篷布置。图注中的物资调拨量涉及多个地区，无法从照片中直接计数。",
     AERIAL),
    ("2026-12-15 21:15", "救援", "四支救援队伍的安置进展", "应急管理部",
     "截至 15 日 8 时，通报涉及的四支安全生产应急救援队伍搭建了 26 顶帐篷，设置了 116 张床铺，并协助清障、供电和供暖。统计范围限于这四支队伍。",
     "https://www.mem.gov.cn/xw/yjglbgzdt/202612/t20261215_742858.shtml"),
    ("2026-12-15 20:19", "交通", "震中三个乡镇的村道通行进展", "央视网",
     "据 15 日 14 时的情况，震区中心三个乡镇的村道及村组道路已经畅通，部分背阴路段当时仍有结冰。通行情况需查当地最新发布。",
     "https://news.cctv.com/2026/12/15/ARTI1AUAzs1aqKrOrZY7JRNw261215.shtml"),
    ("2026-12-15 19:24", "视频", "谢家岔村开始搭建活动板房", "新华社",
     "15 日下午，会宁县老君坡镇谢家岔村安置点已搭起 4 间活动板房。报道中的 100 间是该安置点预计搭建的总量。",
     "https://www.news.cn/politics/20261215/92105aac9b504a4e80b6c64462ee9af8/c.html"),
    ("2026-12-15 19:24", "视频", "物资运到柳家岔村，开始发放", "新华社",
     "雨雪让进村道路变得湿滑，部分救援队伍一度受阻。15 日，记者在会宁县柳家岔村看到物资陆续抵达，救援人员开始分发。",
     "https://www.news.cn/20261215/6b45502de493409d94b38282e76b531d/c.html"),
    ("2026-12-15 11:49", "震情", "会宁主震后记录到 143 次余震", "甘肃省地震局",
     "统计截至 15 日 11 时。其间最大的一次为 14 日 8 时 11 分发生在宁夏西吉县的 3.0 级地震。",
     "https://www.gsdzj.gov.cn/info/1026/30731.htm"),
    ("2026-12-15 11:08", "图集", "风雪中的震后第一夜", "新华社",
     "14 日的镜头记录了甘肃会宁柳家岔村安置点的通信保障，以及宁夏西吉红庄村的电力抢修。两个现场分属不同县。",
     GALLERY),
    ("2026-12-15 09:52", "图集", "柳家岔村安置点的夜晚", "新华社",
     "从帐篷里的取暖设备到餐食供应，记者记录了会宁县老君坡镇一个安置点的首夜。图文中也能看到救援人员和通信保障车辆抵达的经过。",
     "https://www.news.cn/20261215/0d7586117ec5490fbe2431fe3774db4c/c.html"),
    ("2026-12-14 23:59", "供电", "安置点的帐篷如何接电", "新华社",
     "据国网甘肃省电力公司，会宁震区在 14 日 22 时 15 分前恢复供电。报道具体记录了柳家岔村集中安置点 35 顶帐篷的接电工作。",
     "https://www.news.cn/local/20261214/7d5ec8b65cf04ec3b33036cf659e96cf/c.html"),
    ("2026-12-14 17:00", "救援", "首批中央救灾物资抵达会宁", "应急管理部",
     "当日 16 时，首批中央救灾物资抵达灾区。到达、发放和实际使用是三个不同的时间点。",
     "https://www.mem.gov.cn/xw/yjglbgzdt/202612/t20261214_742638.shtml"),
    ("2026-12-14 09:13", "震情", "中国地震台网正式测定", "新华社",
     "北京时间 14 日 5 时 13 分，甘肃省白银市会宁县发生 5.8 级地震，震源深度 10 千米。", OBS),
)

REPORTS = (
    ("2024-09-21", "江西新余佳乐苑临街店铺“1·24”特别重大火灾事故调查报告",
     "https://www.mem.gov.cn/gk/zfxxgkpt/fdzdgknr/202409/t20240921_501979.shtml"),
    ("2023-10-25", "北京丰台长峰医院“4·18”重大火灾事故调查报告",
     "https://www.mem.gov.cn/gk/zfxxgkpt/fdzdgknr/202310/t20231025_466731.shtml"),
    ("2023-05-21", "湖南长沙“4·29”特别重大居民自建房倒塌事故调查报告",
     "https://www.mem.gov.cn/gk/sgcc/tbzdsgdcbg/2023dcbg_5532/202305/t20230521_451391.shtml"),
    ("2022-01-21", "河南郑州“7·20”特大暴雨灾害调查报告",
     "https://www.mem.gov.cn/xw/bndt/202201/t20220121_407106.shtml"),
)


def editorial_rows():
    """Public place names in the body are searchable even if absent from a headline."""
    rows = []
    context = {}
    for pub, kind, title, publisher, summary, url in UPDATES:
        rows.append((pub, "甘肃会宁地震 · " + title, url))
        context[url] = " ".join((kind, publisher, summary))
    return rows, context


def event_search(name, day):
    year, month, date = day.split("-")
    return f"{name} {year}年{int(month)}月{int(date)}日"


def search_links(query):
    """Only compose links. Queries leave the page for a search engine on explicit click."""
    q = " ".join(query.split())[:90]
    if not q:
        return {}
    return {
        "查新闻": "https://www.bing.com/news/search?" + urlencode({"q": q}),
        "找图片": "https://www.bing.com/images/search?" + urlencode({"q": q + " 现场"}),
        "查政府通报": "https://www.bing.com/search?" + urlencode({"q": q + " site:gov.cn"}),
        "找调查报告": "https://www.bing.com/search?" + urlencode({"q": q + " 调查报告 site:gov.cn"}),
    }
