function createArticle(api) {
  const {archive, report, dossiers, state, icon, esc, meta, link} = api
  const {books,index,lead,events,lanes,nodes,date} = archive
  const pageLink = n => {
    const {url,label} = sourcePage(report,n)
    return link(url,label,"pageLink")
  }
  const pad = n => String(n).padStart(2,"0")
  const stamp = e => (e.approximate ? "约 " : "") + e.time.slice(-5)
  const credit = (d,n) => link(d.sources[n].url,"资料 "+(n+1),"credit")
  function timeline() {
    const picked = events[state.event], group = nodes(state.lane), n = group.indexOf(state.event)
    return `<div class="line"><h2>关键时刻</h2><span class="rule"></span>
      <small>北京时间 · 时段观测按结束时间排列</small></div>
      <div class="lanes">${lanes.map(name=>`<button data-lane="${esc(name)}" aria-pressed="${state.lane===name}">
      ${esc(name)} <small>${nodes(name).length}</small></button>`).join("")}</div>
      <div class="split">
        <div class="stream" aria-label="调查时间线" role="group">${group.map(i=>{
          const e=events[i]
          return `<button data-event="${i}" aria-pressed="${state.event===i}">
          <time>${e.time.slice(5,10).replace("-","/")}　${stamp(e)}</time>
          <b>${esc(e.title)}</b></button>`
        }).join("")}</div>
        <section class="evidence" aria-live="polite"><div class="eyebrow">${esc(picked.lane)}
          <span>${pad(n+1)} / ${pad(group.length)}</span></div>
          <h3><time>${stamp(picked)}</time> ${esc(picked.title)}</h3>
          <small>${picked.time.slice(0,10)}　·　${picked.approximate ? "报告记载为约时" : "调查报告摘编"}</small>
          <p>${esc(picked.text)}</p>
          <div class="turn">${pageLink(picked.page)}
            <button data-step="-1" aria-label="上一节点" ${n===0?"disabled":""}>${icon("back")}</button>
            <button data-step="1" aria-label="下一节点" ${n===group.length-1?"disabled":""}>${icon("arrow")}</button></div>
        </section>
      </div>`
  }
  function observations() {
    const stats = [["7 月 20 日 16－17 时",201.9],["7 月 20 日全天",624.1],["郑州平均全年",640.8]]
    return `<div class="line"><h2>一小时、一天与一年</h2><span class="rule"></span>${pageLink(4)}</div>
      <div class="panel rainScale"><h3>郑州国家气象站降雨量与郑州平均年降雨量</h3>
      ${stats.map(([label,n])=>`<div><span>${label}</span>
      <i><b style="width:${100*n/640.8}%"></b></i><strong>${n} 毫米</strong></div>`).join("")}
      <p>7 月 20 日，最强一小时的降雨量约占当日的 32.4%。当日总量接近郑州平均年降雨量。
      此处比较累计雨量。第一行的雨量已计入第二行。</p></div>
      <div class="line"><h2>统计范围</h2><span class="rule"></span>${pageLink(4)}</div>
      <div class="two"><article class="panel"><h3>区域降雨</h3>
      <p>7 月 17 日 8 时至 23 日 8 时，郑州市累计降雨 400 毫米以上的面积为 5,590 平方公里。
      其中，600 毫米以上的面积为 2,068 平方公里。</p></article>
      <article class="panel"><h3>直接经济损失</h3><p>调查报告核查评估河南省直接经济损失 1,200.6 亿元，
      其中郑州市 409 亿元，占全省 34.1%。郑州市的数值已包含在省级总额内。</p></article></div>`
  }
  function findings(d) {
    return d.findings.map(row=>`<article class="finding"><h3>${esc(row.title)}</h3>
      <p>${esc(row.text)} ${credit(d,row.source)}</p></article>`).join("")
  }
  function chapters() {
    return `<div class="line"><h2>六个调查问题</h2><span class="rule"></span><small>依据调查报告摘编，附核对建议</small></div>
      <div class="two">${report.chapters.map((row,i)=>`<article class="panel"><div class="eyebrow">${pad(i+1)}
      ${pageLink(row.page)}</div><h3>${esc(row.title)}</h3><p>${esc(row.text)}</p></article>`).join("")}</div>`
  }
  function sequence(d) {
    return `<ol class="sequence">${d.timeline.map(t=>`<li><time>${esc(t.date)}</time>
      <p>${esc(t.text)} ${credit(d,t.source)}</p></li>`).join("")}</ol>`
  }
  function bibliography(d) {
    return `<ol class="refs">${d.sources.map((s,i)=>`<li><div><small>资料 ${i+1}　 ${esc(s.publisher)}　·　${esc(s.date)}</small>
      ${link(s.url,s.title)}</div></li>`).join("")}</ol>
      <div class="linked">${d.event_ids.map(id=>`<button data-record="${esc(id)}">${icon("file")}
      ${esc(index.get(id).name)} <code>${esc(id)}</code> ${icon("arrow")}</button>`).join("")}</div>`
  }
  function question(d) {
    return `<aside class="question"><h3>待研究的问题</h3><p>${esc(d.question)}</p></aside>`
  }
  function download(title) {
    return `<button class="primary" data-do="download">${icon("download")}${title}</button>`
  }
  function share() {
    return `<button data-do="share">${icon("link")}分享此页</button>`
  }
  function back() {
    return `<button class="back" data-do="home">${icon("back")}返回首页</button>`
  }
  function article() {
    const d = books.get(state.first)
    const featured = d === lead
    const sections = featured ? ["时间线","现场影像","降雨与损失","调查分析","事件全程","资料出处"] : ["事件全程","现场影像","调查分析","资料出处"]
    if(!sections.includes(state.section)) state.section=sections[0]
    let body
    switch (state.section) {
      case "时间线": body=timeline(); break
      case "现场影像": body=photoSection(api,d); break
      case "降雨与损失": body=observations(); break
      case "调查分析": body=(featured ? chapters() : findings(d)) + question(d); break
      case "事件全程": body=`<div class="two course"><div><h2>事件经过</h2>${sequence(d)}</div>
          <div><h2>重点发现</h2>${findings(d)}${question(d)}</div></div>`; break
      case "资料出处": body=`<div class="line"><h2>原始资料与编纂记录</h2></div>${bibliography(d)}`; break
    }
    return `<div class="actions">${back()}${share()}<button data-do="compare">${icon("compare")}双案对照</button>${download("导出简报")}</div><div class="shareLine" hidden></div>
      <article class="intro"><div class="eyebrow">${esc(meta(d)[0])}　/　${date(d).replaceAll("-",".")}</div>
      <h1>${esc(d.title)}</h1><p>${esc(d.standfirst)}</p></article>
      <div class="sections">${sections.map(s=>`<button data-section="${s}" aria-pressed="${state.section===s}">${s}</button>`).join("")}
      ${featured ? link(report.source,"调查报告原文","pdf") : ""}</div>
      <div class="sectionBody">${body}</div>`
  }
  function comparison() {
    const pair = [books.get(state.first),books.get(state.second)]
    const row = (heading,render) => `<div class="line"><h2>${heading}</h2><span class="rule"></span></div>
      <div class="two compare">${pair.map(d=>`<div>${render(d)}</div>`).join("")}</div>`
    return `<div class="actions">${back()}${share()}<button data-do="swap">${icon("swap")}交换两案</button>${download("导出双案简报")}</div><div class="shareLine" hidden></div>
      <div class="intro"><h1>双案对照</h1>
      <p>并排阅读两篇专题。日期按各自事件顺序排列，统计范围与调查截止时间请分别核对。</p></div>
      <div class="two choices">${pair.map((d,i)=>`<section class="panel choice">
        <label>${i===0?"甲案":"乙案"}<select aria-label="${i===0?"甲案":"乙案"}" data-slot="${i}">
        ${dossiers.map(o=>`<option value="${esc(o.key)}" ${o===d?"selected":""} ${o===pair[1-i]?"disabled":""}>${esc(o.title)}</option>`).join("")}
        </select></label><div class="plate ${meta(d)[3]}" aria-hidden="true"></div>
        <div class="byline">${esc(meta(d)[0])}　/　${date(d)}
        <button data-open="${esc(d.key)}">研读专题 ${icon("arrow")}</button></div><p>${esc(d.standfirst)}</p></section>`).join("")}</div>
      ${row("事件经过",sequence)}${row("重点发现",findings)}
      <div class="two">${pair.map(question).join("")}</div>${row("资料出处",bibliography)}`
  }
  return {timeline,article,comparison}
}
