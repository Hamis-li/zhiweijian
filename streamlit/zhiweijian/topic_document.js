// Use text only from indexed public records and the reader's explicitly selected items.
function topicEscape(value) {
  return String(value ?? "").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]))
}

function topicLink(row, label=row.title) {
  const url = topicURL(row.url)
  return url ? `<a href="${topicEscape(url)}" target="_blank" rel="noopener noreferrer">${topicEscape(label)} <span aria-hidden="true">↗</span></a>` : topicEscape(label)
}

// Only use a complete sentence from a matching published snippet. Do not
// combine casualty counts, turn publication dates into event dates, or infer cause.
function topicLead(plan,rows) {
  const tokens=topicParts(plan.event?.query || plan.name).tokens
  if(!tokens.length) return null
  const day=plan.event?.date
  const ranked=[]
  for(const r of rows) {
    if(r.kind!=="报道" || r.origin!=="检索结果" || !r.note) continue
    if(day && Math.abs(Date.parse(r.date.slice(0,10))-Date.parse(day))>14*86400000) continue
    const note=r.note.replace(/^(?:中新网|中新社)[^。]{0,22}?日电\s*(?:[(（][^）)]{1,30}[)）])?\s*/,"")
      .replace(/^央视网消息[：:]\s*/,"")
    for(const raw of note.split(/(?<=[。！？])/)) {
      const line=raw.trim()
      if (line.length<14 || line.length>76 || !line.endsWith("。") ||
          /死亡|伤亡|遇难|受伤|失踪|获刑|判决|责任|原因|谣|传言|传闻|不实|网传|或将|可能|预计|记者|据悉|截至|[<>…]|\/\//.test(line)) continue
      const text=topicFold(line)
      if (!tokens.every(t=>text.includes(t))) continue
      if(!/发生|起火|倒塌|坍塌|爆炸|登陆|地震|降雨|暴雨|洪水|洪涝|垮塌|塌方|滑坡/.test(line)) continue
      const md=topicParts(line).md
      if(day && md && md!==topicMonthDay(day)) continue
      const value=(/\d+月\d+日/.test(line)?4:0)+(/\d+时/.test(line)?3:0)+(/发生/.test(line)?2:0)
      if(value>=3) ranked.push({value,r,line})
    }
  }
  return ranked.sort((a,b)=>b.value-a.value)[0] || null
}

function topicHeading(plan, rows) {
  const esc = topicEscape
  const title = plan.event?.name || plan.name
  const day = plan.event?.date
  const selected=topicLead(plan,rows)
  const dates = rows.filter(r=>r.date).map(r=>r.date.slice(0,10)).sort()
  const period = !dates.length ? "暂无明确资料日期" : dates[0]===dates.at(-1) ? dates[0] : dates[0]+" 至 "+dates.at(-1)
  const media = rows.filter(r=>["图集","视频"].includes(r.kind)).length
  const reports = rows.filter(r=>topicClass(r.kind)==="report").length
  const count = (n,label)=>`<div><b>${n}</b><small>${label}</small></div>`
  return `<header class="tp-mast">
    <div><div class="tp-label">案例专题　 /　 ${day ? "案例日期　"+esc(day) : "事发日期待核对"}</div>
    <h2>${esc(title)}</h2><p>资料日期　${esc(period)}</p></div>
    <div class="tp-stats">${count(rows.length,"收录出处")}${count(media,"图集与视频")}${count(reports,"调查与评估")}</div>
    ${selected?`<div class="tp-lead"><span>报道摘录</span><q>${esc(selected.line)}</q>
      ${topicLink(selected.r,selected.r.publisher+"　"+selected.r.date.slice(0,10))}</div>`:""}
  </header>`
}

// Pick at most one representative source per stage. Labels describe the
// material, never a finding about liability, casualties or the event date.
function topicMoments(rows,plan) {
  const picks=new Map()
  const choose=(label, match, list=rows)=>{
    const row=list.find(r=>!picks.has(r.url) && match(r))
    if (row) picks.set(row.url,label)
    return !!row
  }
  const lead=plan && topicLead(plan,rows)
  if(lead) picks.set(lead.r.url,"报道摘录")
  const latest=[...rows].reverse()
  const press=r=>["报道","图集","视频","专题出处","官方通报"].includes(r.kind)
  choose("现场影像",r=>r.kind==="图集" && /现场|救援|直击|航拍|拍摄|实拍/.test(r.title))
    || choose("影像资料",r=>r.kind==="图集")
    || choose("早期报道",r=>press(r) && !/周年|调查|重建|纪念|宣判/.test(r.title))
  choose("救援与处置",r=>press(r) && /搜救结束|救援结束|救援工作结束|搜救完成|搜救工作结束|完成转移|全部获救|无被困人员/.test(r.title),latest)
    || choose("救援与处置",r=>press(r) && /安置|救援|施救|营救|抗洪|抢险|搜救|救出|获救|救治|疏散|救灾|排查/.test(r.title))
  choose("调查报告",r=>r.kind==="调查报告")
    || choose("调查进展",r=>press(r) && /调查组|调查报告|调查评估|调查结果/.test(r.title),latest)
  choose("后续评估",r=>r.kind==="评估报告",latest)
    || choose("恢复与重建",r=>press(r) && /重建|重开|恢复|清淤|复课|复工|消退|回迁|返家/.test(r.title),latest)
  choose("司法材料",r=>r.kind==="司法材料",latest)
    || choose("司法报道",r=>r.kind==="司法报道",latest)
  if(picks.size<3) choose("部门通报",r=>r.kind==="官方通报",latest)
  if(picks.size<3) choose("视频资料",r=>r.kind==="视频")
  if(picks.size<3) choose("报道线索",r=>r.kind==="报道",latest)
  return picks
}

function topicHighlights(rows) {
  const marked=rows.filter(r=>r.phase)
  const media=marked.find(r=>r.kind==="图集")||marked[0]
  const picks=marked.length>3?[media,marked.find(r=>r.phase==="调查报告")||marked.find(r=>r!==media && r.phase!=="报道摘录"),marked.at(-1)]:marked
  const blocks=picks.filter((r,i)=>r && picks.indexOf(r)===i).map(r=>
    `<section><small>${topicEscape(r.phase)}</small><h4>${topicLink(r)}</h4>
      <div class="tp-info">${topicEscape(r.publisher)}　${topicEscape(r.date.slice(0,10))}</div></section>`)
  return blocks.length>1 ? `<div class="tp-picks">${blocks.join("")}</div>` : ""
}

function topicArticle(r, id, interactive=false) {
  const esc=topicEscape
  const note=r.note ? `<p>${r.origin==="检索结果"?"<strong>检索摘要　</strong>":""}${esc(r.note)}</p>` : ""
  const small=[r.publisher, r.origin, r.retained ? "保留上次结果" : "", r.checked ? r.checked+" 读取" : ""].filter(Boolean).map(esc).join("　·　")
  return `<article class="tp-row" data-group="${topicClass(r.kind)}" data-focus="${!!r.phase}">
    <time>${esc(r.date.slice(0,10)) || "日期待核"}<small>${esc(r.basis)} ${esc(r.date.slice(11))}</small></time>
    <div class="tp-main"><div class="tp-info"><b>${esc(r.kind)}</b>${r.phase && r.phase!==r.kind ? esc(r.phase)+"　·　":""}${small}</div>
      <h4>${topicLink(r)}</h4>${note}
      ${!interactive?`<div class="tp-url">${esc(r.url)}</div>`:""}
    </div>
    ${interactive?`<button class="tp-remove" data-omit="${id}" aria-label="移出专题 · ${esc(r.title)}">移出</button>`:""}
  </article>`
}

function topicGroups(rows) {
  const types = {all:"全部", focus:"关键进展", photo:"图集",video:"视频",report:"调查与评估",official:"官方通报",law:"法规与司法",press:"其他报道"}
  return Object.entries(types).map(([key,label])=>[key,label,rows.filter(r=>topicMatches(r,key)).length])
    .filter(([key,,n])=>n && (key!=="focus" || n<rows.length))
}

function topicMatches(r,key) {
  return key==="all" || (key==="focus" ? !!r.phase : topicClass(r.kind)===key)
}

function topicTabs(rows, active) {
  return topicGroups(rows).map(([key,label,n])=>`<button data-type="${key}" aria-pressed="${active===key}">${label} <span>${n}</span></button>`).join("")
}

function topicSnapshotControls() {
  const root=document.querySelector(".topic")
  const field=root.querySelector("input")
  const rows=[...root.querySelectorAll("article")]
  const tabs=[...root.querySelectorAll("[data-type]")]
  const status=root.querySelector("[role=status]")
  const print=root.querySelector("#print")
  let group="all"
  function filter() {
    const tokens=field.value.trim().toLowerCase().split(/\s+/)
    let count=0
    for(const a of rows) {
      const show=(group==="all" || group===a.dataset.group || (group==="focus" && a.dataset.focus==="true")) && tokens.every(t=>a.textContent.toLowerCase().includes(t))
      a.hidden=!show
      if(show) count++
    }
    for(const b of tabs) b.setAttribute("aria-pressed", String(group===b.dataset.type))
    root.querySelector(".tp-overview").hidden = count !== rows.length
    const lead=root.querySelector(".tp-lead")
    if(lead) lead.hidden=!rows.some(r=>!r.hidden && r.querySelector("a")?.href===lead.querySelector("a").href)
    status.textContent=count ? "已显示 "+count+" / "+rows.length+" 条" : "没有匹配项，请调整筛选。"
    print.disabled=!count
  }
  field.oninput = filter
  for(const b of tabs) b.onclick=()=>{group=b.dataset.type;filter()}
  print.onclick=()=>window.print()
  root.querySelector("#reset").onclick=()=>{group="all";field.value="";filter()}
  filter()
  root.querySelector(".tp-tools").hidden=false
}

function topicDocument(plan, rows, css, stamp) {
  const title=topicEscape(plan.event?.name || plan.name)
  // No query history, private workspace, raw feed or excluded row enters the file.
  const script="("+topicSnapshotControls.toString()+")()"
  return `<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; connect-src 'none'; form-action 'none'">
<title>知危鉴 · ${title}</title><style>body{margin:0;background:#f6f5ef}.topic{max-width:1220px;margin:auto;padding:28px 44px 58px}
  ${css}</style></head><body>
<main class="topic">
  <div class="tp-rule"><strong>知危鉴　/　案例资料简报</strong><span>导出于 ${topicEscape(stamp)}　北京时间</span></div>
  ${topicHeading(plan,rows)}
  <p class="tp-caption">按资料时间排列，日期不详的条目列在末尾。关键进展按题名和资料类别选取。内容来自标题、检索摘要或人工整理，需联网打开原文核对。文件不自动更新。</p>
  <div class="tp-overview">${topicHighlights(rows)}</div>
  <div class="tp-tools" hidden><div class="tp-tabs">${topicTabs(rows,"all")}</div>
    <input type="search" placeholder="在本简报中查找" aria-label="查找资料">
    <button id="reset">重置</button><button id="print" class="tp-accent">打印所选</button></div>
  <div class="tp-caption" role="status"></div>
  ${rows.map((r,i)=>topicArticle(r,i)).join("")}
  <footer>图集与视频由原发布方提供。报道发布时间与拍摄时间可能不同，搜索摘要可能不完整。人工补充的资料未经平台核验。</footer>
</main><script>${script}<\/script></body></html>`
}
