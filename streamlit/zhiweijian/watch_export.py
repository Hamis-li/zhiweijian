"""Source indexes for event follow-up. Exports never contain the visitor's search."""
import csv
import io

from watch_feeds import matching_reports, matches_quake
from watch_sources import FEEDS, REPORTS, UPDATES, editorial_rows

FOLLOW = ("mem", "gs", "news")


def watchlist(snapshots):
    """Return unique source links for the focus event, even before first successful refresh."""
    public = [(row.published, row.title, row.url)
              for channel in FOLLOW if channel in snapshots
              for row in snapshots[channel].rows if matches_quake(row)]
    stories, _ = editorial_rows()
    return list(matching_reports(public + stories, ""))


def sources(snapshots):
    """Annotate homepage items and dated summaries separately, including overlapping URLs."""
    result = {}
    for key, snapshot in snapshots.items():
        agency = FEEDS[key][0]
        status = "保留上次结果" if snapshot.failed else "栏目读取成功"
        for row in snapshot.rows:
            result[row.url] = (agency, "链接日期" if key == "news" else "栏目日期",
                               snapshot.fetched, status)
    for _, _, url in REPORTS:
        result.setdefault(url, ("应急管理部", "发布日期", "", "精选报告"))
    for _, _, _, publisher, _, url in UPDATES:
        result.setdefault(url, (publisher, "发布时间", "", "本站摘编"))
    return result


def _safe(value):
    return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value


def source_csv(rows, labels):
    """Preserve unconfirmed month/day precision and distinguish it from check time."""
    data = io.StringIO(newline="")
    writer = csv.writer(data)
    writer.writerow(["日期原值", "日期依据", "发布方或栏目", "标题或摘编题名", "原文链接",
                     "最近成功读取时间（北京时间）", "来源状态", "摘编所据发布时间（北京时间）", "摘编所据发布方"])
    published = {row[-1]: (row[0], row[3]) for row in UPDATES}
    for date, title, url in rows:
        agency, basis, read_at, status = labels[url]
        stamp, publisher = published.get(url, ("", ""))
        writer.writerow([_safe(field) for field in
                         (date, basis, agency, title, url, read_at, status, stamp, publisher)])
    return data.getvalue().encode("utf-8-sig")
