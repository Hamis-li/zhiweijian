"""Streamlit bridge to a visitor's own encrypted review versions."""
from hashlib import sha256
from pathlib import Path

import streamlit as st

from case_versions import VERSION_BYTES, combine, compare, decode_version, encode_version


_HTML = """
<section>
  <label>版本口令
    <input id="password" type="password" autocomplete="off" maxlength="256"
           placeholder="保存或解密时输入，仅在此浏览器使用">
  </label>
  <div id="create">
    <label>再次输入新版本口令
      <input id="repeat" type="password" autocomplete="off" maxlength="256"
             placeholder="保存时需确认，至少 10 个字符">
    </label>
    <div class="tools">
      <button id="save" class="main">在本机保存新版本</button>
      <button id="export">直接下载加密备份</button>
    </div>
  </div>
  <label>本机版本
    <select id="versions"><option value="">正在打开本机数据库…</option></select>
  </label>
  <div class="tools">
    <button id="load">解密并预览</button>
    <button id="copy">下载所选版本</button>
    <details>
      <summary>删除版本</summary>
      <label><input type="checkbox" id="confirmDelete">确认删除所选本机版本，无法撤销</label>
      <button id="delete">确认删除</button>
    </details>
  </div>
  <label>从文件恢复
    <input type="file" id="file" accept=".zwj">
  </label>
  <button id="import">解密文件并预览</button>
  <p id="status" role="status" aria-live="polite"></p>
</section>
"""

_CSS = """
section {font:inherit;color:inherit;max-width:46rem;padding:0.15rem 0.1rem}
label {display:block;margin:0.75rem 0 0.45rem;font-size:0.92rem}
input:not([type=checkbox]),select {
  box-sizing:border-box;display:block;margin-top:0.25rem;width:100%;min-width:0;
  padding:0.55rem;background:var(--st-secondary-background-color,transparent);color:inherit;
  border:1px solid #8a817466;border-radius:0.5rem;font:inherit
}
option {background:var(--st-background-color,white);color:var(--st-text-color,#202124)}
.tools {display:flex;flex-wrap:wrap;align-items:center;gap:0.5rem}
button,summary {cursor:pointer;font:inherit;font-size:0.92rem;min-height:2.6rem}
summary {line-height:2.6rem}
button {padding:0.4rem 0.85rem;border:1px solid #95857299;background:transparent;color:inherit;border-radius:0.5rem}
button.main {background:#805a1a;border-color:#805a1a;color:white}
button:hover:enabled {border-color:currentColor}
button:disabled {opacity:0.55;cursor:default}
#status {margin:0.55rem 0 0;font-weight:600;overflow-wrap:anywhere}
"""

_vault = st.components.v2.component(
    "zhiweijian.review_vault",
    html=_HTML, css=_CSS, js=Path(__file__).with_suffix(".js").read_text(encoding="utf-8"),
)


def _preview(library, curated, content):
    st.subheader("恢复前核对")
    st.caption("只恢复你本人保存且信任的审核状态。其他人提供的版本，请保留「仅取材料」并逐篇复核。")
    pending_only = st.checkbox("仅取材料，全部作为待审导入", value=True)
    replace = st.radio("恢复方式", ["仅补充新材料", "替换本次会话"], horizontal=True) == "替换本次会话"
    try:
        incoming = decode_version(content, curated, pending_only=pending_only)
        proposed = combine(library, incoming, replace=replace)
    except ValueError as exc:
        st.error(str(exc))
        return
    approved = sum("target" in item for item in proposed.values())
    changes = compare(library, proposed)
    st.caption(f"恢复后共 {len(proposed)} 篇 · 待审 {len(proposed) - approved} 篇 · 已关联 {approved} 篇")
    if not replace:
        st.caption("已存在的材料沿用当前审核结果，含已撤回的记录。")
    if not changes:
        st.info("当前内容无需变更。")
        return
    st.dataframe(changes, hide_index=True, width="stretch")
    if replace and library:
        st.warning("替换会移除未包含在此版本中的材料，并覆盖当前审核结果。请先保存当前版本。")
    # Binding confirmation to both snapshots prevents stale consent across reruns.
    digest = sha256((encode_version(library) + encode_version(proposed)).encode()).hexdigest()
    confirmed = st.checkbox("我已核对变更，确认恢复这些材料和所选审核状态", key="vault_confirm_" + digest)
    if st.button("确认恢复", type="primary", disabled=not confirmed, key="vault_apply_" + digest) and confirmed:
        st.session_state.case_library = proposed
        st.session_state.pop("last_case_batch", None)
        st.session_state.pop("case_preview", None)
        st.session_state.vault_notice = f"已恢复 {len(changes)} 项变更。可前往「导入与审核」核对。"
        st.rerun()


def render_versions(library, curated):
    st.subheader("我的审核版本")
    st.caption("版本保存在这个浏览器的本机数据库中。清理站点数据或关闭无痕窗口可能丢失版本，"
               "建议另存加密文件。口令遗失后无法恢复。请使用独立口令。")
    st.caption("点击解密预览后，材料和审核说明将发送到当前应用会话供你核对。口令留在浏览器中。")
    if message := st.session_state.pop("vault_notice", None):
        st.success(message)
    if "case_preview" in st.session_state:
        if st.button("取消预览"):
            del st.session_state.case_preview
            st.rerun()
        _preview(library, curated, st.session_state.case_preview)
        return
    if library:
        reviewed = sum("target" in item for item in library.values())
        st.write(f"当前待审 {len(library) - reviewed} 篇 · 已关联 {reviewed} 篇")
    else:
        st.info("可解密已有版本，或先到「导入与审核」加入材料再保存。")
    result = _vault(key="case_vault", data={"content": encode_version(library) if library else "",
                                            "limit": VERSION_BYTES}, on_preview_change=lambda: None)
    if result.preview:
        st.session_state.case_preview = result.preview
        st.rerun()
