"""Build the linked GitHub preview or a self-contained public HTML download."""
import argparse
import json
from functools import lru_cache
from html import escape
from pathlib import Path
from string import Template

from reader import BASE, EXTRAS, READER_SCRIPTS, _asset, public_data
from studio import MARK
from watch_sources import APP, FEEDS, REPORTS, editorial_rows
from watch_ui import event_digest, event_header

STYLES = ("reader.css", "watch.css", "desktop.css", "topic.css")


def _read(name):
    return (BASE / name).read_text(encoding="utf-8")


def _relative(name):
    return "art/" + name


def _payload(asset):
    # Everything here comes from the published collection. Never add session state.
    data = public_data(asset=asset)
    data["photos"]["collection"] = {key: asset(name) for key, name in EXTRAS.items()}
    stories, notes = editorial_rows()
    data.update(standalone=True, stories=stories, reports=REPORTS, notes=notes, topicCss=_read("topic.css"))
    return json.dumps(data, ensure_ascii=False, indent=1, allow_nan=False).replace("<", r"\u003c")


def _script(src):
    if "</script" in src.lower():
        raise ValueError("Unexpected HTML in a script")
    return src


def render_desktop(*, linked):
    """Linked files work in an extracted repository. Portable files need no sibling files."""
    asset = _relative if linked else _asset
    styles = []
    for name in STYLES:
        if linked:
            styles.append(f'<link rel="stylesheet" href="{name}">')
        else:
            styles.append("<style>\n" + _read(name).strip() + "\n</style>")
    # Local file URLs cannot import external ES modules in most browsers.
    parts = []
    for name in (*READER_SCRIPTS[:-1], "topic_document.js", "topic_view.js", "desktop.js"):
        if linked:
            parts.append(f'<script src="{name}"></script>')
        else:
            parts.append("<script>\n" + _script(_read(name)).strip() + "\n</script>")
    entry = _script(_read(READER_SCRIPTS[-1])).strip()
    parts.append('<script type="module">\n' + entry + '\nstartDesktop(mount)\n</script>')
    html = Template(_read("desktop.template.html")).substitute(
        mark=MARK, styles="\n".join(styles), scripts="\n".join(parts), payload=_payload(asset),
        header=event_header(asset("huining-usgs-v5.jpg")), digest=event_digest(),
        app=escape(APP, quote=True), directory=escape(FEEDS["reports"][1], quote=True),
    ).rstrip() + "\n"
    # Preserve verbatim inline scripts in downloads. Avoid indented blank lines in Git.
    if linked:
        return "\n".join(line.rstrip() for line in html.split("\n"))
    return html


@lru_cache(maxsize=1)
def portable_reader():
    """Generate a single immutable file, lazily and independently of all online services."""
    return render_desktop(linked=False).encode("utf-8")


def main():
    parser = argparse.ArgumentParser(description="生成知危鉴电脑浏览器演示")
    output = parser.add_mutually_exclusive_group(required=True)
    output.add_argument("--linked", action="store_true", help="刷新仓库内的 desktop.html")
    output.add_argument("--output", type=Path, help="另存为可单独分发的 HTML 文件")
    args = parser.parse_args()
    if args.linked:
        (BASE / "desktop.html").write_bytes(render_desktop(linked=True).encode("utf-8"))
    else:
        if args.output.suffix.lower() != ".html" or args.output.resolve() == BASE / "desktop.html":
            parser.error("请指定另外一个 .html 文件名")
        content = portable_reader()
        with args.output.open("xb") as out:
            out.write(content)


if __name__ == "__main__":
    main()
