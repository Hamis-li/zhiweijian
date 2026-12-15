"""知危鉴 · 灾害调查与复盘工作台。"""
import streamlit as st

from studio import apply_design, wordmark

st.set_page_config(page_title="知危鉴 · 灾害调查与复盘", layout="wide",
                   page_icon=":material/terrain:", initial_sidebar_state="expanded")

HOME = "研究首页"
LIBRARY = "📚 灾害案例库"
COMPARE = "双案对照"
WORKSPACE = "材料工作台"
NAV = {
    HOME: "研究首页", "事件跟踪": "事件跟踪", LIBRARY: "案例检索", COMPARE: "双案对照",
    "📊 灾害数据可视化": "历史统计", "🔍 在线搜索·可视化": "地震目录",
    "🗺 在线态势地图": "态势地图", "⚡ 实时天气仪表盘": "城市天气",
    WORKSPACE: "材料工作台", "🧭 应急方案模块": "方法与说明",
}


def offline_reader():
    # Deferred by Streamlit until the visitor explicitly requests the public file.
    from desktop import portable_reader
    return portable_reader()


def show_library():
    st.session_state.module = LIBRARY


def study_guide():
    import data_online
    st.title("方法与说明")
    st.caption("研究范围、资料来源与复盘时需要留意的限制")
    st.subheader("先辨别资料，再作比较")
    st.dataframe([
        {"资料": "编纂记录", "用途": "按时间、地点、类别定位出处", "限制": "包含同一过程的不同记录，条数不能代表实际灾害次数。"},
        {"资料": "专题档案", "用途": "按事件还原经过并对照来源", "限制": "个别材料有不同的统计截止日期，应以对应原文为准。"},
        {"资料": "在线观测", "用途": "检索提供方在指定范围内的目录和观测", "限制": "数据可能修订，未返回数据不能解释为没有发生事件。"},
        {"资料": "个人材料", "用途": "对照原文后自行关联、撤回和备份", "限制": "不进入公共专题和历史统计。离开前请主动保存版本。"},
    ], hide_index=True, width="stretch")
    st.subheader("怎样组织一次桌面复盘")
    st.write("选定事件与时间窗，列出当时已知信息和后续调查结论。用原始出处核对时间、范围和单位，再比较不同部门掌握的信息。")
    st.caption("以下为课堂讨论框架。分工、时限和处置要求必须以适用的正式预案与主管部门发布的信息为准。")
    p = st.selectbox("复盘环节", data_online.EMERGENCY_PLANS, format_func=lambda p: p["name"])
    st.markdown("**按环节查找依据**")
    st.dataframe([{"顺序": i, "事项": step, "示例分工": owner,
                   "建议核对": "时间、责任记录、原始通报和反馈"}
                  for i, (step, owner) in enumerate(zip(p["flow"], p["flow_owners"]), 1)],
                 hide_index=True, width="stretch")
    st.caption("本平台用于资料查询、研究与教学。封面插图用于辨识专题，具体地貌和现场情况请查原始资料。")


def run():
    if "entry_checked" not in st.session_state:
        from public_routes import PUBLIC_KEYS, entry_route
        st.session_state.entry_checked = True
        supplied = {k: st.query_params.get_all(k) for k in PUBLIC_KEYS if k in st.query_params}
        if all(len(values) == 1 for values in supplied.values()):
            st.session_state.update(entry_route({k: v[0] for k, v in supplied.items()}))
    destination = st.session_state.pop("next_module", None)
    if destination in NAV:
        st.session_state.module = destination
    with st.sidebar:
        wordmark()
        tab = st.radio("模块", list(NAV), format_func=NAV.get, key="module", label_visibility="collapsed")
        st.divider()
        dark = st.toggle("深色模式", key="dark_mode")
        if tab in (HOME, COMPARE, "🧭 应急方案模块"):
            st.download_button("下载离线演示", offline_reader, "知危鉴-桌面演示.html",
                               mime="text/html", on_click="ignore", type="tertiary",
                               icon=":material/download:", key="offline_reader",
                               help="可断网查阅公开专题与现场影像。外部原文需联网，个人材料不包含在内。")
        st.html('<a class="zwj-code" target="_blank" rel="noopener noreferrer" '
                'href="https://github.com/Hamis-li/zhiweijian/tree/main/streamlit/zhiweijian">GitHub 源码　↗</a>')
    apply_design(dark)

    if tab in (HOME, COMPARE):
        from reader import render_reader
        render_reader("compare" if tab == COMPARE else "home", dark)
    elif tab == "事件跟踪":
        from watch_ui import watch
        watch(dark)
    elif tab in (LIBRARY, WORKSPACE):
        from case_ui import render_cases
        render_cases(workspace=tab == WORKSPACE)
    elif tab.startswith("📊"):
        from history_ui import tab_academic
        tab_academic()
    elif tab.startswith("🧭"):
        study_guide()
    else:
        from weather_ui import tab_weather
        from live_ui import tab_map, tab_search_viz
        st.button("返回灾害案例库", key="back_to_cases", type="tertiary",
                  icon=":material/arrow_back:", on_click=show_library)
        render = {"🔍": tab_search_viz, "🗺": tab_map, "⚡": tab_weather}[tab[0]]
        auto_on = st.sidebar.toggle("自动刷新当前视图", value=True, key="auto_refresh")
        interval = st.sidebar.select_slider("刷新间隔（秒）", options=[30, 60, 120, 300],
                                            value=60, disabled=not auto_on)
        if auto_on:
            render = st.fragment(run_every=interval)(render)
        render()


run()
