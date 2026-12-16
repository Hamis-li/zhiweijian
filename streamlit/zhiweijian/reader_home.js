// The public catalogue can be read without requests to any monitoring service.
function createHome({archive, records, dossiers, report, state, icon, link, meta, esc, data}) {
  const {lead, events, years, max, date, search} = archive

  function card(d) {
    const [place,title,blurb,art] = meta(d)
    return `<button class="card" data-open="${esc(d.key)}">
      <span class="plate ${art}" aria-hidden="true"></span>
      <span class="cardBody"><span class="byline">${esc(place)}<time>${date(d).replaceAll("-",".")}</time></span>
      <strong>${esc(title)} ${icon("link")}</strong><span class="pitch">${esc(blurb)}</span></span></button>`
  }
  function catalogue() {
    return `<div class="line"><h2>按年浏览</h2><span class="rule"></span>
      <small>每条编纂记录计一次，同一事件可有多条记录</small></div>
      <div class="yearbar">${years.map(([y,n])=>`<button data-year="${y}" ${n ? "" : "disabled"}
        aria-label="${y} 年 · ${n} 条记录"><b>${n}</b>
        <span style="height:${Math.round(58*n/max)}px"></span>${y}</button>`).join("")}</div>
      <p class="fine">封面与题图均为专题插画。事件经过与数据请参阅各篇列出的原始资料。</p>`
  }
  function track() {
    return `<div class="watchbar"><button data-do="watch">
      <span class="pulse">事件跟踪</span><time>2026.12.14</time><strong>甘肃会宁 5.8 级地震</strong>
      <span class="detail">当地情况、震情与救援通报</span>${icon("arrow")}</button>
      ${link(data.gallery, "新华社现场图集")}</div>`
  }
  function results() {
    const {rows,selected} = search(state.query, state.year)
    const hint = state.query.trim().split(/\s+/)
    const follow = !state.year && hint.every(term =>
      ["甘肃 白银 会宁县 西吉 宁夏 地震 5.8 现场图集 震情 通报 2026 12 14","会宁地震","甘肃会宁地震","甘肃地震","宁夏西吉地震","白银地震","会宁5.8级地震"].some(s=>s.includes(term)))
    return `<div class="line"><h2>${state.year ? state.year+" 年　" : ""}${selected.length} 篇专题 · ${rows.length} 条记录</h2>
      <span class="rule"></span><button data-do="clear">清除搜索 ${icon("close")}</button></div>
      ${follow ? track() : ""}
      ${state.query.trim() ? `<div class="moreSearch"><button data-do="search">查“${esc(state.query.slice(0,36))}”的报道、图片与调查报告 ${icon("arrow")}</button>
        ${data.standalone ? '<small>离线生成，只使用本文件内的资料。</small>' :
          `<label><input type="checkbox" id="topicOnline" ${state.localTopic?"":"checked"}> 联网查找</label>
          <small>${state.localTopic?"仅整理站内资料。":"生成时会把检索词发送给央视网和中国新闻网，请勿输入个人信息。"}</small>`}</div>` : ""}
      <p id="topicError" role="status"></p>
      ${selected.length ? `<div class="cards">${selected.map(card).join("")}</div>` : ""}
      ${!follow && !rows.length && !selected.length ? '<p class="empty">编纂库暂无匹配记录。点击「生成专题」继续查找，或补充年份、地点和事件类型。</p>' : ""}
      <div class="matches">${rows.map(r=>`<button data-record="${esc(r.id)}">
        <time>${esc(r.date)}</time><b>${esc(r.name)}</b><span>${esc(r.province)}</span>
        <span>${esc(r.subtype)}</span><code>${esc(r.id)}</code>${icon("arrow")}</button>`).join("")}</div>`
  }
  function body() {
    if (state.query.trim() || state.year) return results()
    const hero = `<section class="hero">
      <div class="flag">调查报告深读<span></span>河南 · 郑州</div>
      <h2>郑州“7·20”特大暴雨</h2>
      <p>从山洪暴发到地铁停运，沿着五条时间线，<br>还原极端降雨下城市内外的关键时刻。</p>
      <div class="call"><button data-open="${lead.key}">进入专题 ${icon("arrow")}</button>
      <a href="#photos" data-photos="zhengzhou-2021">现场影像 ${icon("arrow")}</a>
      <span>${events.length} 个时间节点　/　${report.chapters.length} 项调查分析</span></div>
      <small>专题插画</small></section>`
    return `${state.all ? "" : track() + hero}
      <div class="line"><h2>${state.all ? "全部专题" : "精选专题"}</h2>
        <span class="rule"></span><button data-do="all">${state.all ? "返回精选" : "查看全部 "+dossiers.length+" 篇"} ${icon("arrow")}</button></div>
      <div class="cards">${(state.all ? dossiers : dossiers.slice(1,4)).map(card).join("")}</div>
      ${catalogue()}`
  }
  function home() {
    return `<div class="bar"><div class="titling"><h1>研究首页</h1>
      <span>${dossiers.length} 篇专题　·　${records.length} 条编纂记录</span></div>
      <div class="topicLaunch"><label class="lookup">${icon("search")}<input type="search" autocomplete="off" aria-label="检索专题和编纂记录"
        placeholder="输入案例名，回车生成专题" value="${esc(state.query)}" maxlength="90"><kbd>/</kbd></label>
        <button class="startTopic" data-do="topic">生成专题 ${icon("arrow")}</button></div></div>
      <div id="results">${body()}</div>`
  }
  function record() {
    const r = archive.index.get(state.record)
    const available = dossiers.filter(d=>d.event_ids.includes(r.id))
    return `<div class="actions"><button class="back" data-do="return">${icon("back")}返回上一页</button></div>
      <article class="intro"><div class="eyebrow">编纂记录　/　${esc(r.id)}
      <button data-do="topic" data-local-name="${esc(r.date+" "+r.name)}">整理站内资料生成专题 ${icon("arrow")}</button></div>
      <h1>${esc(r.name)}</h1><p>${esc(r.date)}　·　${esc(r.province)}　·　${esc(r.category)} / ${esc(r.subtype)}</p></article>
      <section class="panel"><h2>编纂出处</h2><p>${esc(r.source)}</p>
      ${r.source_url ? link(r.source_url, "访问来源网站") : ""}<p class="fine">部分编纂记录指向发布机构的栏目，报告与具体材料请核对专题中的资料出处。</p></section>
      ${available.length ? `<div class="line"><h2>相关专题</h2></div><div class="cards">${available.map(card).join("")}</div>` : ""}`
  }
  return {home,body,record}
}
