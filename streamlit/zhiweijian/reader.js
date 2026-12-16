// Shared entry point for the live desk and the portable desktop edition.
export default function mount({parentElement, data, setTriggerValue}) {
  const root = parentElement.querySelector("#desk")
  const {records,dossiers,report,view,start,standalone} = data
  const archive = createArchive(dossiers,records,report)
  const {books,index,nodes,events,initialState} = archive
  root.__readerHandlers?.abort()
  const controller = root.__readerHandlers = new AbortController()
  const signal = controller.signal
  const esc = escapeReader
  const $ = s => root.querySelector(s)
  const symbols = {
    arrow:"M4 12h16m-6-6 6 6-6 6", back:"M20 12H4m6 6-6-6 6-6", link:"M5 19 19 5M6 5h13v13",
    search:"M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0m-2 5 6 6",
    file:"M5 2h10l4 4v16H5zM14 2v5h5M9 11h6M9 15h6", close:"M6 6l12 12M6 18 18 6",
    compare:"M2 5h8v14H2zM14 5h8v14h-8z", download:"M12 2v13m-5-5 5 5 5-5M4 15v5h16v-5",
    swap:"M3 8h18l-5-5M21 16H3l5 5",
  }
  const icon = name => `<svg aria-hidden="true" viewBox="0 0 24 24" stroke-width="1.7" fill="none"
    stroke="currentColor" stroke-linejoin="round" stroke-linecap="round"><path d="${symbols[name]}"/></svg>`
  const link = (url,label,cls="") => /^https?:\/\//i.test(url)
    ? `<a class="${cls}" target="_blank" rel="noopener noreferrer" href="${esc(url)}">${esc(label)} ${icon("link")}</a>`
    : esc(label)
  const cards = {
    "zhengzhou-2021":["河南 · 郑州","郑州“7·20”特大暴雨","一小时的极端降水，如何影响一座城市的地上与地下？","rain"],
    "zhouqu-2010":["甘肃 · 舟曲","舟曲特大山洪泥石流","两条冲沟涌出的泥石流，如何阻断白龙江、改变县城的退水过程？","earth"],
    "doksuri-2023":["福建 · 京津冀","台风“杜苏芮”与华北暴雨","从福建沿海登陆到华北持续降雨，追踪残余环流与永定河洪峰。","wind"],
    "luding-2022":["四川 · 泸定","泸定地震与高山峡谷滑坡","沿大渡河谷核对地震烈度、滑坡分布与道路中断的关联。","mountain"],
    "jishishan-2023":["甘肃 · 青海","积石山地震与液化流滑","震动之后，青海民和的房屋为何遭到流动土体掩埋？","earth"],
    "mangkhut-2018":["广东 · 香港","台风“山竹”与风暴潮","分清天文潮位、风暴增水和实测水位，再看沿岸水浸。","wind"],
  }
  const meta = d => cards[d.key] || ["专题",d.title,d.standfirst,"mountain"]
  const state = root.__research = (!start && root.__research) || initialState(view,start,data.location,data.eventIds)
  root.classList.toggle("night", !!data.dark)
  root.style.setProperty("--rain", "url(" + data.cover + ")")
  root.style.setProperty("--plates", "url(" + data.plates + ")")

  const api = {data, archive, state, records, dossiers, report, icon, link, meta, esc}
  const {home,body,record} = createHome(api)
  const {article,comparison,timeline} = createArticle(api)
  const screens = {home,read:article,compare:comparison,record}

  function centerNode(selector) {
    const list = $(".stream")
    if (!list) return
    const selected = list.querySelector("[aria-pressed=true]")
    if (selected) list.scrollTop = selected.offsetTop - (list.clientHeight-selected.clientHeight)/2
    if (selector) $(selector)?.focus({preventScroll:true})
  }
  function render({top=false,focus=null}={}) {
    root.innerHTML = screens[state.mode]()
    centerNode()
    if (top) {
      root.scrollIntoView({block:"start"})
      const heading = $("h1")
      heading?.setAttribute("tabindex","-1")
      heading?.focus({preventScroll:true})
    }
    if (focus) $(focus)?.focus({preventScroll:true})
  }
  function save() {
    const selected = [books.get(state.first)]
    if (state.mode==="compare") selected.push(books.get(state.second))
    const blob = new Blob([buildBrief(selected, report)],{type:"text/html;charset=utf-8"})
    const url = URL.createObjectURL(blob)
    const anchor = document.createElement("a")
    anchor.href = url
    anchor.download = "知危鉴-" + selected.map(d=>meta(d)[1]).join("-对照-") + ".html"
    root.append(anchor)
    anchor.click()
    anchor.remove()
    setTimeout(()=>URL.revokeObjectURL(url),30000)
  }
  function chooseNode(i,focus) {
    if (!events[i] || !nodes(state.lane).includes(i)) return
    state.event=i
    if ($(".shareLine")) $(".shareLine").hidden=true
    $(".sectionBody").innerHTML=timeline()
    centerNode(focus || "[data-event][aria-pressed=true]")
  }
  function step(delta) {
    const group=nodes(state.lane)
    chooseNode(group[group.indexOf(state.event)+delta])
  }
  function buildTopic(recordName) {
    const raw=(recordName || state.query).trim()
    if (!raw) return setTriggerValue("jump",{view:"topic",name:""})
    const p=topicPlan(raw,data.catalogue)
    if (!p.name) {
      if (recordName) return setTriggerValue("jump",{view:"topic",name:""})
      $("#topicError").textContent="请输入公开的事件名称，可加上年份和地点。请勿填写网址或个人信息。"
      return
    }
    const local=!!(recordName || standalone || state.localTopic)
    setTriggerValue("jump",{view:"topic",name:p.name,terms:p.terms,local,
      online:!local && !p.ambiguous && (!p.broad || !!p.event)})
  }
  function showHome() {
    if (!standalone && view==="compare") return setTriggerValue("jump","home")
    state.mode="home"
    render({top:true})
  }
  function openBook(key, section="时间线") {
    if (!books.has(key)) return
    if (!standalone && view==="compare") return setTriggerValue("jump",{view:"home",key})
    if (state.second===key) state.second=state.first
    state.first=key
    state.mode="read"
    state.section=section
    render({top:true})
  }
  function compare() {
    if (!standalone && view!=="compare") return setTriggerValue("jump",{view:"compare",key:state.first})
    state.mode="compare"
    render({top:true})
  }
  function showPhoto(button) {
    const figure = button.closest("figure")
    const overlay = document.createElement("dialog")
    overlay.className="photoViewer"
    overlay.setAttribute("aria-label",figure.querySelector("img").alt)
    overlay.innerHTML=`<div class="photoFrame"></div><div class="photoTools">
      <span></span><button data-do="scale" aria-pressed="false">原始尺寸</button>
      <button data-do="closePhoto" aria-label="关闭大图">${icon("close")}关闭</button></div>`
    overlay.querySelector("span").textContent=figure.querySelector("time").textContent+" · "+figure.querySelector("img").alt
    overlay.querySelector(".photoFrame").append(figure.querySelector("img").cloneNode())
    overlay.addEventListener("close",()=>{overlay.remove();button.focus({preventScroll:true})},{once:true})
    overlay.addEventListener("click",e=>{if(e.target===overlay)overlay.close()})
    root.append(overlay)
    overlay.showModal()
  }
  async function share() {
    const href=readingLink(data.app,state,data.eventIds)
    const area=$(".shareLine")
    area.hidden=false
    area.innerHTML=`<label>公开链接<input readonly aria-label="公开链接" value="${esc(href)}"></label>
        <span role="status">选中后复制</span><button data-do="dismiss" aria-label="关闭链接">${icon("close")}</button>`
    area.querySelector("input").select()
    try {
      await navigator.clipboard.writeText(href)
      area.querySelector("[role=status]").textContent="链接已复制"
    } catch {}
  }
  function clearSearch() {
    state.query=""
    state.year=null
    render({focus:"input"})
  }
  root.addEventListener("click",e=>{
    const photo = e.target.closest("[data-photos]")
    if (photo) {
      e.preventDefault()
      return openBook(photo.dataset.photos,"现场影像")
    }
    const el=e.target.closest("button")
    if (!el || el.disabled) return
    const a=el.dataset
    if ("open" in a) return openBook(a.open)
    if ("record" in a && index.has(a.record)) {
      if (!standalone) return setTriggerValue("jump",a.record)
      state.record=a.record
      state.from=state.mode
      state.mode="record"
      return render({top:true})
    }
    if ("year" in a) {
      state.year=Number(a.year)
      state.query=""
      return render({top:true,focus:"input"})
    }
    if ("section" in a) {
      if (a.section==="现场影像" && data.photos.available.includes(state.first) && data.photos.imageKey!==state.first && !standalone)
        return setTriggerValue("jump",{key:state.first,view:"home",section:"photos"})
      state.section=a.section
      return render({focus:"[data-section][aria-pressed=true]"})
    }
    if ("lane" in a) {
      state.lane=a.lane
      const choices=nodes(state.lane)
      return chooseNode(choices.includes(state.event)?state.event:choices[0],"[data-lane][aria-pressed=true]")
    }
    if ("step" in a) return step(Number(a.step))
    if ("event" in a) return chooseNode(Number(a.event))
    switch(a.do) {
      case "enlarge": return showPhoto(el)
      case "closePhoto": return el.closest("dialog").close()
      case "scale": {
        const enabled=el.closest("dialog").classList.toggle("zoomed")
        el.setAttribute("aria-pressed",String(enabled))
        el.textContent=enabled?"适应窗口":"原始尺寸"
        return
      }
      case "watch": return setTriggerValue("jump","watch")
      case "topic": return buildTopic(a.localName)
      case "reports": return setTriggerValue("jump","reports")
      case "search": return setTriggerValue("jump",{view:"search",query:state.query})
      case "share": return share()
      case "dismiss": $(".shareLine").hidden=true; return $("[data-do=share]")?.focus()
      case "rainEvent":
        state.section="时间线"
        state.lane="雨情与汛情"
        state.event=data.eventIds.indexOf("0720-1700-rain")
        return render({focus:"[data-event][aria-pressed=true]"})
      case "all": state.all=!state.all; return render({top:true})
      case "clear": return clearSearch()
      case "home": return showHome()
      case "return": state.mode=state.from || "home"; return render({top:true})
      case "compare": return compare()
      case "download": return save()
      case "swap":
        [state.first,state.second]=[state.second,state.first]
        return render({focus:'[data-do="swap"]'})
    }
  },{signal})
  root.addEventListener("input",e=>{
    if (!e.target.matches("input[type=search]")) return
    state.query=e.target.value
    $("#results").innerHTML=body()
  },{signal})
  root.addEventListener("change",e=>{
    if (e.target.id==="topicOnline") {
      state.localTopic=!e.target.checked
      $("#results").innerHTML=body()
      return $("#topicOnline").focus()
    }
    if (!e.target.matches("select[data-slot]")) return
    const slot=e.target.dataset.slot, key=e.target.value
    if (books.has(key) && key!==(slot==="0"?state.second:state.first)) {
      state[slot==="0"?"first":"second"]=key
    }
    render({focus:'[data-slot="'+slot+'"]'})
  },{signal})
  root.addEventListener("keydown",e=>{
    if (e.isComposing) return
    if (e.target.matches("input[type=search]") && e.key==="Enter") {
      e.preventDefault()
      return buildTopic()
    }
    if (e.target.matches("input[type=search]") && e.key==="Escape") {
      e.preventDefault()
      clearSearch()
    }
    if (e.target.matches("[data-event]") && ["ArrowUp","ArrowDown"].includes(e.key)) {
      e.preventDefault()
      step(e.key==="ArrowUp" ? -1 : 1)
    }
  },{signal})
  document.addEventListener("keydown",e=>{
    if (e.key!=="/" || e.metaKey || e.ctrlKey || e.altKey || e.isComposing || !root.isConnected || root.hidden) return
    const target=e.composedPath()[0]
    if (target.matches?.("input,textarea,select,[contenteditable=true]") || !$(".lookup input")) return
    e.preventDefault()
    $(".lookup input").focus()
  },{signal})
  if (standalone) {
    document.querySelector("#homeLink")?.addEventListener("click",showHome,{signal})
    document.querySelector("#compareLink")?.addEventListener("click",compare,{signal})
  }
  render()
  return () => controller.abort()
}
