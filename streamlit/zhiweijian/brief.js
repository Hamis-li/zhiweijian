function buildBrief(dossiers, report) {
  if (!Array.isArray(dossiers) || ![1, 2].includes(dossiers.length)
      || !dossiers.every(d => d && typeof d === "object" && !Array.isArray(d))) {
    throw new TypeError("请选择一篇或两篇专题档案。");
  }

  // Only the fields rendered below belong in the public document.
  const plain = value => typeof value === "string" || typeof value === "number" ? String(value) : "";
  const entities = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
  const esc = value => plain(value).replace(/[&<>"']/g, ch => entities[ch]);
  const items = value => Array.isArray(value) ? value : [];
  // Keep the indices intact even when a source entry is malformed.
  const records = value => items(value).map(row => row && typeof row === "object" ? row : {});
  function safeUrl(value) {
    if (typeof value !== "string" || !/^https?:\/\/[^/]/i.test(value)
        || /[\s\\<>"'\u0000-\u001f\u007f]/.test(value)) return "";
    try {
      const url = new URL(value);
      return url.hostname && !url.username && !url.password ? url.href : "";
    } catch {
      return "";
    }
  }

  const link = (url, label) => url
    ? `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(label)}</a>`
    : esc(label);
  const fullLink = url => url
    ? `<span class="url">${link(url, url)}</span>`
    : '<span class="url">缺少可核对的网页地址</span>';
  const paired = dossiers.length === 2;
  const kind = paired ? "双案对照" : "单案研读";
  const title = dossiers.map(d => esc(d.title)).join(" 与 ");
  const data = dossiers.map((d, i) => ({
    id: i === 0 ? "a" : "b",
    tag: paired ? (i === 0 ? "甲" : "乙") : "",
    title: esc(d.title), intro: esc(d.standfirst), question: esc(d.question),
    refs: items(d.event_ids).map(esc).join("、"),
    timeline: records(d.timeline), points: records(d.findings), sources: records(d.sources)
  }));
  const deep = dossiers.some(d => d.key === "zhengzhou-2021") && report;
  const events = deep ? records(report.events) : [];
  const chapters = deep ? records(report.chapters) : [];
  const pdf = deep ? safeUrl(report.source).split("#")[0] : "";
  const today = new Date().toLocaleDateString("zh-CN", {
    year: "numeric", month: "long", day: "numeric", timeZone: "Asia/Shanghai"
  });

  // Anchor names use local positions, never supplied identifiers.
  function cite(d, index) {
    if (!Number.isInteger(index) || index < 0 || !plain(d.sources[index]?.title)) {
      return '<span class="citation">出处待核</span>';
    }
    const ref = d.sources[index];
    return `<a class="citation" href="#${d.id}-s${index + 1}" title="${esc(ref.title)}">[${d.tag}${index + 1}]</a>`;
  }

  function bibliography(d) {
    return `<section class="sources" id="${d.id}-sources">
      <h3>原始出处 <small>日期为原文公开日期</small></h3>
      <ol>${d.sources.map((s, i) => `<li id="${d.id}-s${i + 1}">
        <b>[${d.tag}${i + 1}]</b><div><strong>${esc(s.title)}</strong>
        <span class="publisher">${esc(s.publisher)}　<time>${esc(s.date)}</time></span>
        ${fullLink(safeUrl(s.url))}</div>
      </li>`).join("")}</ol>
    </section>`;
  }

  function article(d) {
    return `<article id="${d.id}" class="sheet">
      <div class="eyebrow">${paired ? "案例" + d.tag : "专题档案"}<span>编纂记录　${d.refs}</span></div>
      <h1>${d.title}</h1>
      <p class="intro">${d.intro}</p>
      <h3>事件时间线 <small>含后续调查与通报</small></h3>
      <ol class="timeline">${d.timeline.map(row => `<li>
        <time>${esc(row.date)}</time><p>${esc(row.text)}${cite(d, row.source)}</p>
      </li>`).join("")}</ol>
      <h3>研读要点 <small>据原文整理</small></h3>
      <ol class="points">${d.points.map(row => `<li><strong>${esc(row.title)}</strong>　${esc(row.text)}${cite(d, row.source)}</li>`).join("")}</ol>
      <aside><h3>研究问题 <small>待进一步查证</small></h3><p>${d.question}</p></aside>
      ${bibliography(d)}
      <a class="back" href="#contents">返回目录 ↑</a>
    </article>`;
  }

  function comparison() {
    const row = (name, render) => `<tr><th scope="row">${name}</th>${data.map(d => `<td>${render(d)}</td>`).join("")}</tr>`;
    const node = (d, step) => step
      ? `<time>${esc(step.date)}</time><p>${esc(step.text)}${cite(d, step.source)}</p>` : "未收录";
    return `<section class="sheet comparison" id="compare">
      <h1>双案对照</h1>
      <p class="intro">先比较两份档案记录了什么，再核对各自使用的时段和资料。首末节点表示本简报的收录范围，可能包含事后调查。编纂记录条数不能直接当作灾害次数。</p>
      <table>
        <thead><tr><th scope="col">比较项</th>${data.map(d => `<th scope="col"><span>案例${d.tag}</span><a href="#${d.id}">${d.title}</a></th>`).join("")}</tr></thead>
        <tbody>
          ${row("编纂记录", d => d.refs)}
          ${row("研究对象", d => d.intro)}
          ${row("首个节点", d => node(d, d.timeline[0]))}
          ${row("末个节点", d => node(d, d.timeline[d.timeline.length - 1]))}
          ${row("分析重点", d => d.points.map(f => `<p>${esc(f.title)}${cite(d, f.source)}</p>`).join(""))}
          ${row("资料与日期", d => d.sources.map((s, i) => `<p>${cite(d, i)}${esc(s.publisher)} <time>${esc(s.date)}</time></p>`).join(""))}
          ${row("研究问题", d => d.question)}
        </tbody>
      </table>
      <p class="note">对照提示　资料日期为原文公开日期。比较具体数字前，请核对地区、统计截止时间、单位和分母。研究问题有待查证。</p>
    </section>`;
  }

  function pageLink(page) {
    if (!Number.isInteger(page) || page < 1 || page > 44) return "页码待核";
    return link(pdf && `${pdf}#page=${page + 2}`, `正文 ${page} 页 · PDF ${page + 2} 页`);
  }

  // Two front pages precede the report's printed page 1. Keep tied times together.
  function chronology() {
    const parts = [];
    for (let start = 0; start < events.length;) {
      let end = Math.min(start + 12, events.length);
      while (end < events.length && events[end].time === events[end - 1].time) end++;
      parts.push(events.slice(start, end));
      start = end;
    }
    return parts.map((rows, i) => `<section class="sheet record" id="records-${i + 1}">
      <div class="eyebrow">郑州“7·20”特大暴雨调查报告<span>时间记录　${i + 1} / ${parts.length}</span></div>
      <h2>关键时刻与现场记录</h2>
      <p class="note">北京时间。标有“约”的时刻保留原报告的时间精度。时段观测按结束时间排列，起止时刻见各条记录。同一时刻列出的情况须分别核对。</p>
      <ol>${rows.map(e => {
        const [date, time] = plain(e.time).split(" ");
        return `<li>
          <time><span>${esc(date)}</span><strong>${e.approximate === true ? "约 " : ""}${esc(time)}</strong></time>
          <div><header><strong><em>${esc(e.lane)}</em>${esc(e.title)}</strong><small>${pageLink(e.page)}</small></header>
          <p>${esc(e.text)}</p></div>
        </li>`;
      }).join("")}</ol>
      <footer>出处　${link(pdf, "国务院灾害调查组《河南郑州“7·20”特大暴雨灾害调查报告》")}。正文第 1 页对应 PDF 第 3 页。</footer>
      <a class="back" href="#contents">返回目录 ↑</a>
    </section>`).join("");
  }

  function analysis() {
    return `<section class="sheet chapters" id="analysis">
      <div class="eyebrow">郑州“7·20”特大暴雨调查报告<span>编者研读</span></div>
      <h2>从现场记录到调查结论</h2>
      <p class="note">以下各节依据所引页码概述调查发现，结合原文提出复盘时可继续核查的线索。判断具体责任时请查阅调查报告原文。</p>
      <ol>${chapters.map((c, i) => `<li>
        <header><h3><em>${String(i + 1).padStart(2, "0")}</em>${esc(c.title)}</h3>
        <small>${pageLink(c.page)}</small></header><p>${esc(c.text)}</p>
      </li>`).join("")}</ol>
      <footer><strong>原始报告</strong>　国务院灾害调查组《河南郑州“7·20”特大暴雨灾害调查报告》，2022 年 1 月。${fullLink(pdf)}</footer>
      <a class="back" href="#contents">返回目录 ↑</a>
    </section>`;
  }

  return `<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="referrer" content="no-referrer">
<meta name="author" content="知危鉴">
<meta name="description" content="${kind} · ${title} · 时间线、分析与原始出处">
<title>${title}｜${kind} · 知危鉴研究简报</title>
<style>
  * { box-sizing:border-box }
  :root {
    --ink:#11383b; --accent:#b25032; --paper:#f6f6f1; --muted:#516966; --rule:#c8d4cf;
    --song:"Songti SC","Noto Serif CJK SC","Source Han Serif SC",SimSun,serif;
    --body:"PingFang SC","Microsoft YaHei","Noto Sans CJK SC",sans-serif;
  }
  body { margin:0; color:var(--ink); background:var(--paper); font:16px/1.8 var(--body); overflow-wrap:anywhere }
  main { max-width:1040px; margin:0 auto; padding:36px 30px 72px }
  a { color:var(--ink); text-decoration-color:var(--accent); text-underline-offset:.2em }
  a:hover, a:focus-visible { color:var(--accent) }
  :target { scroll-margin-top:20px }
  li:target { background:#fff2dc }
  .mast, .eyebrow, .record header, .chapters header { display:flex; justify-content:space-between; gap:1em; align-items:baseline }
  .mast { border-bottom:3px solid; padding-bottom:12px; font-size:.9em }
  .mast b { color:var(--accent); font:700 1.6em var(--song); letter-spacing:.15em; margin-right:1em }
  nav { display:flex; gap:.45em 1.5em; flex-wrap:wrap; font-size:.9em; margin:20px 0 26px }
  .sheet { background:white; padding:42px 56px; margin:20px 0; border-top:3px solid var(--ink) }
  h1,h2,h3,p,ol { margin:0; padding:0 }
  ol { list-style:none }
  h1,h2,h3,thead th { font-family:var(--song); line-height:1.4 }
  h1,h2 { font-size:1.95em; margin:.24em 0 }
  h3 { font-size:1.25em; margin:1.3em 0 .4em }
  h3 small { margin-left:.8em; font:normal .72em var(--body); color:var(--muted) }
  .intro { font-size:1.1em; font-family:var(--song) }
  .eyebrow, em { color:var(--accent); font-weight:bold; font-style:normal }
  .eyebrow { font-size:.88em; letter-spacing:.07em }
  .eyebrow span, .note, footer, .publisher, .mast span { color:var(--muted); font-weight:normal; letter-spacing:0 }
  .note, footer { font-size:.88em; margin-top:1em }
  .citation { color:var(--accent); font-size:.87em; font-weight:bold; white-space:nowrap; margin:0 .3em; text-decoration:none }
  time { font-variant-numeric:tabular-nums; white-space:nowrap; color:var(--accent) }
  li { padding:.58em 0; border-top:1px solid var(--rule) }
  .timeline li, .sources li, .record li { display:grid; grid-template-columns:7.5em minmax(0,1fr) }
  .points strong { font-family:var(--song); font-size:1.08em }
  aside { margin-top:1.25em; border-left:3px solid var(--accent); padding:.65em 1em; background:var(--paper) }
  aside h3 { margin:0 0 .25em; color:var(--accent) }
  .sources li { grid-template-columns:3.35em minmax(0,1fr); font-size:.9em }
  .sources b { color:var(--accent) }
  .publisher { margin-left:.8em }
  .publisher time, td p time { color:var(--muted) }
  .url { display:block; font-size:.93em; line-height:1.45; word-break:break-all }
  .url a { color:var(--muted) }
  .back { display:block; text-align:right; margin-top:1.5em; font-size:.88em }
  table { border-collapse:collapse; table-layout:fixed; width:100%; margin-top:1.4em }
  th,td { border:1px solid var(--rule); vertical-align:top; text-align:left; padding:.6em .77em }
  th:first-child { width:15% }
  thead th { font-size:1.04em; border-top:2px solid var(--ink); text-wrap:balance; vertical-align:bottom }
  thead th span { display:block; font:700 .85em var(--body); color:var(--accent); margin-bottom:.33em }
  tbody th { color:var(--accent); background:var(--paper) }
  td p+p { margin-top:.25em }
  .record ol, .chapters ol { margin-top:1.1em; border-bottom:1px solid var(--rule) }
  .record time span { display:block; color:var(--muted); font-size:.85em; font-family:var(--body) }
  .record time strong { display:block; font-size:1.22em; line-height:1.25 }
  em { margin-right:.85em }
  .record header, .chapters header { margin-bottom:.3em }
  .record small, .chapters small { white-space:nowrap; font-size:.83em }
  .chapters h3 { margin:0 }
  .chapters li { padding:1em 0 }
  @media screen and (max-width:760px) {
    main { padding:18px 12px }
    .sheet { padding:21px 16px }
    body { font-size:14px }
    h1,h2 { font-size:1.55em }
    .mast, .eyebrow, .record header, .chapters header { flex-wrap:wrap; gap:.15em }
    .record li, .timeline li { display:block }
    .record time { display:flex; gap:.6em; align-items:baseline }
    .publisher { display:block; margin:0 }
    th,td { font-size:.88em; padding:.4em }
    th:first-child { width:18% }
    td time { white-space:normal }
  }
  @page {
    size:A4 portrait; margin:14mm 15mm 15mm;
    @bottom-left { content:"知危鉴　/　研究简报"; font:9pt sans-serif; color:#516966 }
    @bottom-right { content:counter(page) " / " counter(pages); font:9pt sans-serif; color:#516966 }
  }
  @media print {
    body { background:white; font-size:10.4pt; line-height:1.52 }
    .comparison { font-size:10pt }
    main { padding:0; max-width:none }
    .sheet { margin:0; padding:0; border:0 }
    .sheet + .sheet { break-before:page }
    nav,.back { display:none }
    .mast { margin:0 0 3mm; padding:0 0 1.5mm; border-width:1.3pt }
    h1,h2 { font-size:1.72em }
    h3 { font-size:1.16em; margin:.63em 0 .27em }
    h1,h2,h3,header,.eyebrow { break-after:avoid }
    li,aside,tr,footer { break-inside:avoid }
    a { text-decoration:none }
    li:target { background:transparent }
    li { padding:.32em 0 }
    .points strong { font-size:1em }
    .intro { font-size:1.02em }
    aside { margin-top:.61em; padding:.35em .75em; border-left-width:1.6pt }
    .sources li { font-size:.88em; padding:.25em 0 }
    .url { font-size:.94em; line-height:1.25 }
    .note,footer { margin-top:.56em }
    table { margin-top:3mm }
    th,td { padding:.52em }
    .record ol,.chapters ol { margin-top:.65em }
    .record li { padding:.49em 0 }
    .record header { margin-bottom:.13em }
    .chapters li { padding:1.14em 0 }
  }
</style>
</head>
<body>
<main>
  <header class="mast"><div><b>知危鉴</b>研究简报　/　${kind}</div><span>生成日期　${esc(today)}</span></header>
  <nav id="contents" aria-label="目录">
    <strong>目录</strong>
    ${paired ? '<a href="#compare">双案对照</a>' : ""}
    ${data.map(d => `<a href="#${d.id}">${paired ? "案例" + d.tag : "专题档案"}</a><a href="#${d.id}-sources">${paired ? d.tag + "案出处" : "原始出处"}</a>`).join("")}
    ${events.length ? `<a href="#records-1">郑州调查 · ${events.length} 个时间节点</a>` : ""}
    ${chapters.length ? `<a href="#analysis">郑州调查 · ${chapters.length} 项研读</a>` : ""}
  </nav>
  ${paired ? comparison() : ""}
  ${data.map(article).join("")}
  ${events.length ? chronology() : ""}
  ${chapters.length ? analysis() : ""}
</main>
</body>
</html>`;
}
