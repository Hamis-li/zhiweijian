// Local reading uses the same public model, imagery, references and printable briefs.
function startDesktop(mount) {
  const $ = selector => document.querySelector(selector)
  const data = JSON.parse($("#publicData").textContent)
  $("#publicData").remove()
  const root = $("#desk"), terms = $("#terms")
  const field = $("#field"), isDark = () => document.body.classList.contains("night")
  const sources = [...data.stories, ...data.reports]
  let reportsOnly = false
  function active(name) {
    for (const el of document.querySelectorAll("#shelf nav button")) {
      if (el.id === name) el.setAttribute("aria-current","page")
      else el.removeAttribute("aria-current")
    }
  }
  function show(page,name) {
    for (const el of [root,$("#event"),$("#lookup"),$("#subject")]) el.hidden = el.id !== page
    active(name)
    window.scrollTo(0,0)
    if (page !== "desk") $("#"+page+" h1").focus({preventScroll:true})
  }
  function articleAnchor(url,title) {
    const link = document.createElement("a")
    link.href = url
    link.target = "_blank"
    link.rel = "noopener noreferrer"
    link.textContent = title + " ↗"
    return link
  }
  function results() {
    const query = terms.value.trim().replace(/\s+/g," ")
    const norm = s => s.normalize("NFKC").toLowerCase().replace(/[·•“”\s.\/－-]/g,"")
    const tokens = query.split(" ").map(norm)
    const list = (reportsOnly ? data.reports : sources).filter(([date,title,url]) => {
      const text = norm(date + " " + title + " " + (data.notes[url] || ""))
      return tokens.every(t => text.includes(t))
    })
    const actions = $("#searchActions")
    actions.replaceChildren()
    if (query) {
      const search = (base,label,suffix="") =>
        actions.append(articleAnchor("https://www.bing.com/"+base+"search?q="+encodeURIComponent(query+suffix),label))
      if (!reportsOnly) {
        search("news/","查新闻")
        search("images/","找现场图片"," 现场")
        search("","查政府通报"," site:gov.cn")
      }
      search("","找调查报告"," 调查报告 site:gov.cn")
    }
    $("#matches").replaceChildren(...list.map(([date,title,url]) => {
      const item = document.createElement("div"), time = document.createElement("time")
      time.textContent = date
      item.append(time,articleAnchor(url,title))
      return item
    }))
    $("#found").textContent = list.length ? "本文件收录的匹配资料　"+list.length+" 条" :
      "在本文件中没有找到匹配的资料。请调整关键词，或联网查阅原站。"
  }
  function inspect(reports, query="") {
    reportsOnly = reports
    $("#lookup h1").textContent = reports ? "事故与灾害调查报告" : "查找报道与图片"
    $("#scope").textContent = (reports
      ? "收录四份精选报告的出处。左列显示发布日期，点击题名查看原始发布页。"
      : "在会宁地震摘编和调查报告题名中查找。多个词用空格分隔。") +
      "点击站外搜索时才会向搜索引擎发送检索词。"
    $("#choices").replaceChildren()
    const samples = reports ? ["郑州","长沙","新余","丰台"] : ["谢家岔村 板房","西吉 红庄村","渭南 地震","郑州 暴雨"]
    for (const sample of ["全部", ...samples]) {
      const button=document.createElement("button")
      button.textContent=sample
      button.addEventListener("click", () => { terms.value = sample==="全部" ? "" : sample; results() })
      $("#choices").append(button)
    }
    if (reports) {
      for (const [name,section] of [["研读郑州 7·20","timeline"],["看当时影像","photos"]]) {
        const button=document.createElement("button")
        button.textContent=name
        button.addEventListener("click", () => openTopic(section))
        $("#choices").append(button)
      }
      $("#choices").append(articleAnchor(data.report.source,"调查报告 PDF"))
    }
    terms.value=query.slice(0,90)
    results()
    show("lookup", reports ? "reportsLink" : "searchLink")
    terms.focus()
  }
  let releaseTopic
  function topic(open) {
    releaseTopic?.()
    show("subject","topicLink")
    releaseTopic=mountTopic($("#case-builder"),{
      catalogue:data.catalogue,offline:true,dark:isDark(),open,css:data.topicCss,
      openBook:e=>e.book?openTopic("timeline",e.book):show("event","watchLink")
    })
  }
  function jump(_,value) {
    if (value?.view==="topic") return topic(value.name)
    if (value==="watch") show("event","watchLink")
    else if (value==="reports") inspect(true)
    else if (value?.view==="search") inspect(false,value.query)
  }
  const start = options => mount({parentElement:field, data:{...data,dark:isDark(),...options},setTriggerValue:jump})
  let dispose=start({})
  function openTopic(section,key="zhengzhou-2021") {
    dispose()
    show("desk","homeLink")
    dispose=start({start:key,location:{section}})
    root.querySelector("h1").setAttribute("tabindex","-1")
    root.querySelector("h1").focus()
  }
  $("#watchLink").addEventListener("click", () => show("event","watchLink"))
  $("#topicLink").addEventListener("click", () => topic())
  $("#reportsLink").addEventListener("click", () => inspect(true))
  $("#searchLink").addEventListener("click", () => inspect(false))
  for (const name of ["homeLink","compareLink"]) {
    $("#"+name).addEventListener("click", () => show("desk",name),true)
  }
  terms.addEventListener("input", results)
  $("#theme").addEventListener("click", () => {
    document.body.classList.toggle("night")
    root.classList.toggle("night",isDark())
    $("#case-builder").classList.toggle("tp-dark",isDark())
    $("#theme").setAttribute("aria-pressed",String(isDark()))
    $("#theme").textContent=isDark() ? "浅色模式" : "深色模式"
  })
  new MutationObserver(() => {
    if (!root.hidden) active(root.querySelector(".choices") ? "compareLink" : "homeLink")
  }).observe(root,{childList:true})
}
