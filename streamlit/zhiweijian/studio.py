"""Desktop visual identity for the Streamlit host and the local reader."""
import base64
from pathlib import Path

import streamlit as st

MARK = """<svg fill="none" viewBox="0 0 48 52" width="44" height="48" aria-hidden="true"
stroke="#e8c795" stroke-width="2" stroke-linejoin="round" stroke-linecap="round">
<path d="M24 2 45 14V38L24 50 3 38V14Z M3 32 17 14 26 26 33 18 45 32 M9 35 21 19 M14 36 24 23"/>
<path d="M3 35Q15 29 24 32T45 34 M10 40Q18 35 27 37T39 41 M16 45Q23 40 32 45"/>
<circle cx="29" cy="13" r="2.7" stroke="none" fill="#e8c795"/></svg>"""
ICONS = (
    "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
    "M4 4h15v15a2 2 0 0 0 2 2H5a2 2 0 0 1-2-2V4z M19 9h3v10a2 2 0 0 1-2 2 M7 8h8 M7 12h8 M7 16h5",
    "M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0 M15 15l6 6",
    "M2 5h8v14H2z M14 5h8v14h-8z M6 9h1 M6 12h1 M17 9h1 M17 12h1",
    "M3 3v18h18 M8 16v-5 M13 16V5 M18 16V8",
    "M2 12h5l3-9 4 18 3-9h5",
    "M2 5l7-2 6 2 7-2v16l-7 2-6-2-7 2z M9 3v16 M15 5v16",
    "M7 9a5 5 0 0 1 10-1 M4 4l2 2 M12 1v1 M19 6l2-2 M6 20a4 4 0 1 1 1-8 6 6 0 0 1 11 1 3.5 3.5 0 0 1 0 7z",
    "M2 5h7l2 3h11v12H2z M7 13h10 M7 16h6",
    "M12 6q-5-3-10-2v15q5-1 10 2 5-3 10-2V4q-5-1-10 2v15",
)


def wordmark():
    st.html('<div class="zwj-logo"><div>知危鉴<small>灾害调查与复盘</small></div></div>')


def apply_design(dark):
    css = Path(__file__).with_suffix(".css").read_text(encoding="utf-8")
    emblem = base64.b64encode(MARK.replace("<svg ", '<svg xmlns="http://www.w3.org/2000/svg" ').encode()).decode()
    css += f".zwj-logo::before {{background-image:url(data:image/svg+xml;base64,{emblem})}}"
    for n, path in enumerate(ICONS, 1):
        icon = (f'<svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" '
                f'stroke="black" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">'
                f'<path d="{path}"/></svg>')
        mask = base64.b64encode(icon.encode()).decode()
        css += f""".st-key-module [role=radiogroup] label:has(input[value="{n-1}"])::before {{
            mask: url(data:image/svg+xml;base64,{mask}) center / contain no-repeat;
        }}"""
    if dark:
        css += """
        [data-testid=stAppViewContainer],[data-testid=stMain], [data-testid=stHeader] {
          --bg-color:#11262a; --text-color:#edf3ed; --secondary-bg-color:#243c40;
          --primary-color:#f1bc7e; color:#edf3ed; background:#11262a;
        }
        [data-testid=stMain] :is(h1,h2,h3,h4,h5,h6,a,[data-testid=stCaptionContainer],label) {color:#e6efec}
        [data-testid=stMain] :is([data-testid=stMetricValue],[data-testid=stMetricLabel],
        [data-testid=stRadioOption],[data-testid=stWidgetLabel],[data-testid=stText],
        [data-testid=stCaptionContainer]) * {color:#e6efec}
        [data-testid=stMain] :is(input,textarea,[data-baseweb=select],[data-baseweb=base-input],
        [data-baseweb=select] > div,[data-baseweb=textarea],button[kind=secondary],a[kind=secondary],
        [data-testid=stDownloadButton] button, [data-testid=stLinkButton] a,
        [data-testid=stExpander] summary, [data-testid=stFileUploaderDropzone]) {
          color:#edf3ed; background:#244044; border-color:#496568;
        }
        [data-testid=stMain] :is([data-baseweb=select],input,textarea,button[kind=secondary],
        a[kind=secondary],[data-testid=stLinkButton] a,[data-testid=stDownloadButton] button) * {color:#edf3ed}
        [data-testid=stMain] :is(input,textarea)::placeholder {color:#b6c8c4}
        [data-testid=stMain] :is([data-testid=stAlert], [data-testid=stNotification]) * {color:#e6efec}
        [data-testid=stMain] :is([data-testid=stAlert], [data-testid=stNotification]) {background:#233e42}
        [data-testid=stMain] :is([data-testid=stText],pre) {color:#edf3ed}
        [data-testid=stHeader] {background:transparent}
        """
    st.html(f"<style>{css}</style>")
