// All editing, filtering and exports stay in the browser. Only a new public
// lookup sends a name and its search terms to the Streamlit host.
function mountTopic(root, data, onRequest) {
  const esc=topicEscape
  const catalogue=data.catalogue
  const offline=!!data.offline
  const $=sel=>root.querySelector(sel)
  // Streamlit can render new data into the same element before unmount.
  // Detach the previous handlers before exposing the next set of rows.
  root.__topicHandlers?.abort()
  const controller=root.__topicHandlers=new AbortController()
  const signal=controller.signal
  const examples=["长沙 4·29 自建房倒塌","梅大高速塌方","新余 1·24 火灾",offline?"台风摩羯":"泉州欣佳酒店坍塌","汶川地震"]
  function fresh(name) {
    return {name,hidden:new Set(),included:new Set(),added:[],filter:"all",year:"",keyword:"",draft:null}
  }
  let pack=data.pack || {}
  let state=root.__topic
  if(!state || pack.name!==state.name && !offline) state=root.__topic=fresh(pack.name || "")
  if(offline && data.open!=null) {
    if(data.open!==state.name) state=root.__topic=fresh(data.open)
    pack={name:state.name}
  }
  let plan, sources, items, visible, pending
  const online = !offline && !pack.local
  const samples=names=>names.map(q=>`<button data-sample="${esc(q)}">${esc(q)} <span>↗</span></button>`).join("")
  root.className="topic"+(data.dark?" tp-dark":"")
  root.innerHTML=`<div class="tp-search" role="search">
    <div class="tp-field"><svg viewBox="0 0 24 24" stroke="currentColor" fill="none" stroke-width="1.8" aria-hidden="true"><circle cx="10" cy="10" r="7"/><path d="m15 15 6 6"/></svg>
    <input id="tp-name" aria-label="案例名称" maxlength="90" autocomplete="off" type="search" placeholder="输入事件名称，如 2023 年河北涿州洪水" value="${esc(state.name)}"></div>
    ${offline?"":`<label class="tp-check"><input id="tp-public" type="checkbox" ${online?"checked":""}>联网查找</label>`}
    <button class="tp-accent" data-go>生成专题　→</button></div>
    <p class="tp-caption">${offline?`离线版只查本文件内的资料，也可手动补充。${topicLink({url:catalogue.app+"?story=build"},"打开联网版")}`:"勾选联网查找，提交时将公开案例关键词交给央视网和中国新闻网。请勿输入个人信息。"}　更换案例前请先下载所需资料。</p>
    <div id="tp-message" role="status"></div><div id="tp-result"></div>`
  function message(text){$("#tp-message").textContent=text}
  function start(input) {
    const p=topicPlan(input,catalogue)
    if(!p.name) return message("请填写公开事件名称，使用地名、事件和可选日期。请去掉网址、个人信息和特殊符号。")
    const useNetwork=!offline && $("#tp-public").checked && !p.ambiguous && (!p.broad || p.event)
    if(offline){
      if(state.name!==p.name) state=root.__topic=fresh(p.name)
      pack={name:p.name}
      $("#tp-name").value=p.name
      message("")
      render()
      root.scrollIntoView({block:"start"})
      return
    }
    root.setAttribute("aria-busy","true")
    $("#tp-result").hidden=true
    $("[data-go]").disabled=true
    $("#tp-name").disabled=true
    message(useNetwork?"正在核对新闻、图集、视频和调查目录…":"正在查阅站内资料…")
    onRequest({name:p.name,terms:p.terms,online:!!useNetwork,local:!$("#tp-public").checked})
  }
  function manualBox() {
    return `<details class="tp-add" id="tp-manual"><summary>＋ 补充一条公开资料</summary>
    <p class="tp-caption">可添加报道、公开法规、裁判文书或调查报告。仅在本页整理，不自动打开链接。加入的内容会进入你的下载文件。</p>
    <div class="tp-fields">
      <label>资料题名<input id="tp-title" type="text" maxlength="180" placeholder="如 当地发布的调查进展"></label>
      <label>资料日期（选填）<input id="tp-day" type="date" min="1900-01-01" max="2100-12-31"></label>
      <label>类别<select id="tp-kind">${["报道","图集","视频","调查报告","评估报告","官方通报","法规资料","司法材料","其他"].map(k=>"<option>"+k+"</option>").join("")}</select></label>
      <label class="tp-wide">公开原文网址<input id="tp-url" type="url" maxlength="1500" placeholder="https://…"></label>
      <label class="tp-wide">阅读摘记（选填）<textarea id="tp-note" rows="2" maxlength="450" placeholder="保留地名、统计时点和原文出处，请勿粘贴个人隐私。"></textarea></label>
    </div><button class="tp-accent" data-add>加入本专题</button><span class="tp-error" role="alert"></span>
    </details>`
  }
  function publicLinks() {
    const q=encodeURIComponent(plan.name)
    const l=(path,title)=>topicLink({url:"https://www.bing.com/"+path},title)
    return `<div class="tp-external">继续查找　${l("news/search?q="+q,"新闻")}
    ${l("images/search?q="+q+"%20现场","现场图片")}${l("search?q="+q+"%20site:gov.cn%20调查报告","政府调查报告")}
    ${l("search?q="+q+"%20site:court.gov.cn","法院发布")}${l("search?q="+q+"%20site:npc.gov.cn","人大公开资料")}
    <small>点击后前往搜索引擎</small></div>`
  }
  function details() {
    if (!sources.length) return `<p class="tp-caption">使用站内公开资料和 ${catalogue.reports.length} 条调查、评估报告索引。未联网检索新闻。</p>`
    const ok=sources.filter(s=>!s.failed).length
    const labels=sources.map(s=>`<div><span>${esc(s.name)}</span><span>${s.failed ? (s.fetched?"未连通，保留上次结果":"本次未连通或未能解析"):s.rows.length?"索引返回 "+s.rows.length+" 条":"索引没有结果"}</span><time>${esc(s.fetched)}</time></div>`)
    return `<details class="tp-provenance"><summary>${ok?"已查":"未读到"} ${ok} / ${sources.length} 个公开栏目　·　${ok<sources.length?"部分来源不可用　·　":""}查看检索词和读取时间</summary>
      <p class="tp-caption">联网关键词　${esc(plan.terms)}　 ·　下列数量为筛选前的索引记录数。最近成功读取时间按北京时间显示。</p>${labels.join("")}
      <p class="tp-caption">报道仅保留相关标题和短摘要。历史目录和编纂记录也会参与匹配。未命中不代表没有报道。</p></details>`
  }
  function related() {
    const book=plan.event?.book
    if(book) return `<button id="tp-book">查看站内深读专题　↗</button>`
    if(plan.event?.id==="huining") return `<button id="tp-book">会宁地震持续跟踪　↗</button>`
    return ""
  }
  function render() {
    plan=topicPlan(state.name,catalogue)
    const container=$("#tp-result")
    if(!plan.name) {
      container.innerHTML=`<div class="tp-start"><div class="tp-label">按名称生成　/　公开资料</div>
        <h2>从一个案例开始查找</h2>
        <p>输入地点和事件，按发布时间整理新闻、现场图集、视频和调查材料。可以移出无关报道，再下载一份带出处的简报。</p>
        <div class="tp-examples">${samples(examples)}</div></div>`
      return
    }
    if(plan.ambiguous || plan.broad && !plan.event){
      const choices=plan.choices.map(e=>e.date+"　"+e.name)
      container.innerHTML=`<div class="tp-start"><h2>请再加一个地点或日期</h2>
        <p>“${esc(plan.name)}”可能指向多件事。可以点选下面的案例，或在上方补充地名和年份。</p>
        <div class="tp-examples">${samples(choices.length?choices:examples)}</div></div>`
      return
    }
    const live=pack.name===plan.name && pack.live?.terms===plan.terms ? pack.live : null
    sources=live ? Object.values(live.sources) : []
    const evidence=topicEvidence(plan,catalogue,live)
    if(evidence.years?.length){
      container.innerHTML='<div class="tp-start"><h2>报道分布在不同年份</h2>'+
        '<p>同一名称可能对应不同事件。请选择要查看的年份，其他年份的资料将留在待核对区。</p>'+
        '<div class="tp-examples">'+samples(evidence.years.map(year=>year+"年 "+plan.name))+'</div></div>'+details()
      return
    }
    const map=new Map(evidence.rows.map(r=>[r.url,r]))
    pending=evidence.pending.filter(r=>!state.included.has(r.url))
    for(const r of [...evidence.pending.filter(r=>state.included.has(r.url)),...state.added]){
      if(!map.has(r.url)) map.set(r.url,{...r,origin:r.reason?"手动纳入":r.origin})
    }
    items=[...map.values()].sort((a,b)=>(a.date||"9999").localeCompare(b.date||"9999"))
    const kept=items.filter(r=>!state.hidden.has(r.url))
    const picks=topicMoments(kept,plan)
    for (const r of kept) r.phase=picks.get(r.url) || ""
    const removed=items.filter(r=>state.hidden.has(r.url))
    const years=[...new Set(kept.map(r=>r.date.slice(0,4)).filter(Boolean))].sort()
    if(!years.includes(state.year)) state.year=""
    if(!topicGroups(kept).some(g=>g[0]===state.filter)) state.filter="all"
    const missing=[]
    if(!kept.some(r=>["图集","视频"].includes(r.kind))) missing.push("影像")
    if(!kept.some(r=>topicClass(r.kind)==="report")) missing.push("调查或评估报告")
    const issue=missing.length?`本次未收录${missing.join("、")}。 `:""
    const range=years.length>1 && !plan.event?"资料跨越多个年份，可能涉及同名事件，请按资料年份核对。":""
    const review=(list,button,caption,action)=>list.length ? `<details class="tp-review" id="tp-${action}"><summary>${caption}　${list.length} 条</summary>
      <p class="tp-caption">以下资料均未进入专题与导出文件，核实后可单独加入。</p>
      ${list.map((r,i)=>`<div><span>${esc(r.date.slice(0,10))}　${esc(r.kind)}　${esc(r.publisher)}　${action==="accept"?esc(r.reason):""}<br>${topicLink(r)}
       ${r.note && action==="accept"?"<br>"+esc(r.note):""}</span>
       <button data-${action}="${esc(action==="accept"?i:items.indexOf(r))}">${button}</button></div>`).join("")}</details>`:""
    const shortcuts=`<div class="tp-utils"><div>${details()}</div>
      ${pending.length?`<button data-panel="accept">待核对 ${pending.length}</button>`:""}
      ${removed.length?`<button data-panel="restore">已移出 ${removed.length}</button>`:""}
      <button data-panel="manual">＋ 补充资料</button></div>`
    container.innerHTML=topicHeading(plan,kept)+shortcuts+
      `<div class="tp-notice">${esc(range)}${esc(issue)}${related()}</div>`+
      (kept.length ? `<div class="tp-overview">${topicHighlights(kept)}</div>
      <div class="tp-rule"><h3>资料时间线</h3><span>按资料日期排序　·　关键进展由题名和类别选取，事实请核对原文</span></div>
      <div class="tp-tools"><div class="tp-tabs">${topicTabs(kept,state.filter)}</div>
      <button data-save="csv">出处 CSV　↓</button><button class="tp-accent" data-save="html">下载专题简报　↓</button></div>
      <div class="tp-controls"><input id="tp-keyword" type="search" maxlength="70" placeholder="在结果内搜地点、来源或词语" aria-label="筛选本专题" value="${esc(state.keyword)}">
        ${years.length>1?`<select id="tp-year" aria-label="按资料年份筛选"><option value="">全部资料年份</option>
          ${years.map(y=>`<option ${state.year===y?"selected":""}>${esc(y)}</option>`).join("")}</select>`:""}
        <button id="tp-reset">清除筛选</button><span role="status" id="tp-count"></span></div>
      <div class="tp-list"></div>` :
      `<div class="tp-empty"><h3>${removed.length?"本案的资料已全部移出":"未找到足够匹配的资料"}</h3>
       <p>${removed.length?"可在下方恢复已移出的条目。":"请尝试地名加事件类型，或补充一条原文。当前不会推测事发经过、伤亡数字或事故原因。"}</p></div>`)+
      review(removed,"恢复","已移出","restore")+review(pending,"核对后加入","另有资料待核对","accept")+manualBox()+publicLinks()
    if(state.draft) {
      for(const [id,value] of Object.entries(state.draft)) $("#tp-"+id).value=value
      $(".tp-add").open=true
    }
    filter()
  }
  function filter() {
    const target=$(".tp-list")
    if(!target){visible=[];return}
    const words=state.keyword.trim().toLowerCase().split(/\s+/)
    visible=items.filter(r=>!state.hidden.has(r.url) && topicMatches(r,state.filter)
      && (!state.year||r.date.startsWith(state.year)) && words.every(w=>[r.title,r.date,r.publisher,r.kind,r.note].join(" ").toLowerCase().includes(w)))
    for(const b of root.querySelectorAll("[data-type]")) b.setAttribute("aria-pressed",String(b.dataset.type===state.filter))
    for(const b of root.querySelectorAll("[data-save]")) b.disabled=!visible.length
    $("#tp-count").textContent="查看与下载　"+visible.length+" 条"
    const overview=$(".tp-overview")
    const lead=$(".tp-lead")
    if(lead) lead.hidden=!visible.some(r=>topicURL(r.url)===lead.querySelector("a").href)
    if(overview) overview.hidden=visible.length!==items.filter(r=>!state.hidden.has(r.url)).length
    target.innerHTML=visible.map(r=>topicArticle(r,items.indexOf(r),true)).join("") || '<p class="tp-empty">没有匹配项，请调整关键词或清除筛选。</p>'
  }
  function add() {
    const error=$(".tp-error")
    const val=key=>$("#tp-"+key).value.trim()
    const url=topicURL(val("url"),true), title=val("title"), date=val("day")
    if(!title || !url) {error.textContent="请填写题名和公开 HTTPS 网址，移除登录令牌等参数。";return}
    if(!$("#tp-day").checkValidity()) {error.textContent="请核对日期。";return}
    if([...items,...pending].some(r=>r.url===url)){error.textContent="链接已存在，请在当前列表或待核对区查找。";return}
    state.added.push({date,url,title,kind:val("kind"),note:val("note"),basis:"手填日期",
      publisher:new URL(url).hostname,origin:"手动补充"})
    state.draft=null
    state.keyword=state.year=""
    state.filter="all"
    render()
    message("已加入本专题。补充资料仅保留在当前页面，请及时下载。")
    $(".tp-tools")?.scrollIntoView({block:"center"})
  }
  function save(format) {
    if (!visible?.length) return
    const title=plan.event?.name||plan.name
    const stamp=new Date().toLocaleString("sv-SE",{timeZone:"Asia/Shanghai"}).slice(0,16)
    const content=format==="csv"?topicCsv(title,plan.event?.date||"",visible):topicDocument(plan,visible,data.css,stamp)
    const blob=new Blob([content],{type:(format==="csv"?"text/csv":"text/html")+";charset=utf-8"})
    const a=document.createElement("a")
    a.download="知危鉴-"+title.replace(/[\\/:*?"<>|]/g,"").slice(0,48)+(format==="csv"?"-出处.csv":"-专题简报.html")
    a.href=URL.createObjectURL(blob)
    root.append(a)
    a.click()
    a.remove()
    setTimeout(()=>URL.revokeObjectURL(a.href),30000)
  }
  root.addEventListener("click",e=>{
    const b=e.target.closest("button")
    if(!b) return
    const d=b.dataset
    if("go" in d) return start($("#tp-name").value)
    if(d.sample) return start(d.sample)
    if(d.panel) {
      const section=$("#tp-"+d.panel)
      section.open=true
      section.scrollIntoView({block:"start"})
      section.querySelector(d.panel==="manual"?"input":"summary").focus({preventScroll:true})
      return
    }
    if("add" in d) return add()
    if(d.save) return save(d.save)
    if(d.type){state.filter=d.type; filter();return}
    if(b.id==="tp-reset"){state.filter="all";state.keyword=state.year="";$("#tp-keyword").value="";if($("#tp-year")) $("#tp-year").value="";filter();return}
    if(b.id==="tp-book") return data.openBook?.(plan.event)
    if("omit" in d) state.hidden.add(items[Number(d.omit)].url)
    else if("restore" in d) state.hidden.delete(items[Number(d.restore)].url)
    else if("accept" in d) state.included.add(pending[Number(d.accept)].url)
    else return
    const top=b.getBoundingClientRect().top
    const next=b.closest("article")?.nextElementSibling?.querySelector("button")?.dataset.omit
    render()
    if ("accept" in d || "restore" in d) {
      const panel=$("accept" in d?"#tp-accept":"#tp-restore")
      if(panel) panel.open=true
      else $(".tp-tools")?.scrollIntoView({block:"center"})
    }
    const anchor=next && $('[data-omit="'+next+'"]')
    if(anchor) window.scrollBy({top:anchor.getBoundingClientRect().top-top,behavior:"instant"})
  },{signal})
  root.addEventListener("input",e=>{
    if(e.target.id==="tp-name") message(state.name && e.target.value.trim()!==state.name ?
      "下方仍为上次结果。请按回车或点击「生成专题」查找新案例。" : "")
    if(e.target.id==="tp-keyword"){state.keyword=e.target.value;filter()}
    if(e.target.closest(".tp-add")) {
      state.draft ||= {}
      state.draft[e.target.id.slice(3)]=e.target.value
    }
  },{signal})
  root.addEventListener("change",e=>{if(e.target.id==="tp-year"){state.year=e.target.value;filter()}},{signal})
  root.addEventListener("keydown",e=>{
    if(e.target.id==="tp-name" && e.key==="Enter" && !e.isComposing) {
      e.preventDefault()
      start(e.target.value)
    }
  },{signal})
  root.removeAttribute("aria-busy")
  if(pack.error) message(pack.error)
  render()
  return ()=>controller.abort()
}
