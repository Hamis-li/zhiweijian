"""A self-contained, printable briefing from the same public links as the CSV."""
from base64 import b64encode
from datetime import datetime
from hashlib import sha256
from html import escape
from pathlib import Path
from string import Template

from studio import MARK
from watch_export import FOLLOW, NOTES, sources, watchlist
from watch_feeds import BEIJING
from watch_sources import APP, FEEDS

TEMPLATE = Path(__file__).with_name("watch_brief.template.html")


def _link(url, title):
    return (f'<a href="{escape(url, quote=True)}" target="_blank" rel="noopener noreferrer">'
            f'{escape(title)} <span aria-hidden="true">↗</span></a>')


def _status(key, snapshot):
    agency, url = FEEDS[key]
    if not snapshot or snapshot.failed:
        state = "保留上次结果" if snapshot and snapshot.rows else "本次未读到"
    else:
        state = "读取成功"
    when = snapshot.fetched if snapshot else ""
    return f'<li>{_link(url, agency)}<small>{state}　{escape(when)}</small></li>'


def _item(row, label):
    date, title, url = row
    agency, basis, checked, state = label
    details = ""
    category = "headline"
    if url in NOTES:
        stamp, kind, heading, publisher, summary = NOTES[url]
        category = {"图集": "photo", "视频": "video"}.get(kind, "note")
        byline = f"{publisher}　·　发布 {stamp}"
        details = f"<p>{escape(summary)}</p>"
        if checked:
            details += f"<small>栏目标题　{escape(title)}</small>"
            if state == "保留上次结果":
                details += f"<small>{state}　{escape(checked)}</small>"
    else:
        heading = title
        kind = "栏目标题"
        byline = f"{agency}　·　{basis} {date}"
        details = f"<small>{escape(state)}　{escape(checked)}</small>"
    return (f'<article data-group="{category}">'
            f'<header><b>{kind}</b><span>{escape(byline)}</span></header>'
            f'<h3>{_link(url, heading)}</h3>{details}</article>')


def render_brief(snapshots, created=None):
    """Include only fixed public channels. Keep live titles and notes on the same card."""
    public = {k: snapshots[k] for k in FOLLOW if k in snapshots}
    labels = sources(public)
    rows = watchlist(public)
    notes = {row[-1]: row for row in rows if row[-1] in NOTES}
    highlights = [_item(notes[url], labels[url]) for url in NOTES if url in notes]
    headlines = [_item(row, labels[row[-1]]) for row in rows if row[-1] not in NOTES]
    template = TEMPLATE.read_text(encoding="utf-8")
    script = template.split("<script>", 1)[1].split("</script>", 1)[0]
    digest = b64encode(sha256(script.encode()).digest()).decode("ascii")
    now = created or datetime.now(BEIJING)
    result = Template(template).substitute(
        signature=digest, mark=MARK, stamp=now.astimezone(BEIJING).strftime("%Y-%m-%d %H:%M"),
        count=len(rows), online=APP + "?story=updates",
        statuses="".join(_status(k, public.get(k)) for k in FOLLOW),
        highlights="".join(highlights), headlines="".join(headlines),
    )
    return result.encode("utf-8")
