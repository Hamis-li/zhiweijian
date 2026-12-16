// Pure functions used in both the Streamlit component and portable HTML.
// Only explicit submission can start a network search.
function topicName(input) {
  const q = String(input || "").normalize("NFKC").trim().replace(/\s+/g, " ")
  if (!/^[\u3400-\u9fffA-Za-z0-9 ·•“”‘’"'./()—_、,°-]{2,90}$/.test(q)
      || !/[\u3400-\u9fffA-Za-z]/.test(q)
      || /(?:https?|www)[.:/]|[a-z0-9]\.[a-z]|\d{9,}|密码|密钥|身份证|手机号|家庭住址/i.test(q.replace(/[ ()-]/g, ""))) return ""
  return q
}

function topicURL(value, supplied = false) {
  if (typeof value !== "string" || value.length > 1500 || /[\\\s<>"]/.test(value)) return ""
  try {
    const link = new URL(value)
    if (link.protocol !== "https:" || link.username || link.password || link.port) return ""
    if (supplied && (!link.hostname.includes(".") || link.hostname.endsWith(".local")
        || /^\d+\.\d+\.\d+\.\d+$/.test(link.hostname)
        || [...link.searchParams.keys()].some(k=>/token|secret|password|auth|signature|ticket|session|access_key|apikey|api_key|cookie|credential/i.test(k)))) return ""
    return link.href
  } catch {return ""}
}

function topicFold(s) {
  return String(s || "").normalize("NFKC").toLowerCase()
    .replace(/[\s'‘’"“”·•.、_，,\/()\-—]/g,"")
    .replace(/特别重大|特大|重大|超强|灾害|事故|调查评估报告|调查报告|评估报告|新闻报道|现场图片|相关报道|资料汇总|案例$/g,"")
    .replace(/([\u3400-\u9fff]{2,}?)(?:省|市|县)(?=[\u3400-\u9fff])/g,"$1")
    .replace(/大地震/g,"地震").replace(/坍塌|垮塌|塌方/g,"倒塌")
    .replace(/起火|失火/g,"火灾").replace(/洪水|水灾|洪灾/g,"洪涝")
}

function topicParts(input) {
  let text = String(input || "").normalize("NFKC").toLowerCase()
  text = text.replace(/(?<!\d)((?:19|20)\d{2})([01]\d)([0-3]\d)(?!\d)/,"$1年$2月$3日")
  const year = text.match(/(?<!\d)(?:19|20)\d{2}(?!\d)/)?.[0] || ""
  if (year) text = text.replace(new RegExp(year+"(?:\\s*年)?[./-]?")," ")
  let md = ""
  text = text.replace(/(?:^|[^\d])(\d{1,2})[月·•.\/-](\d{1,2})日?(?![\d级])/,
    (match, m, d) => {
      if (+m < 1 || +m > 12 || +d < 1 || +d > 31) return match
      md = (+m)+"·"+(+d)
      return match.replace(/\d.+/," ")
    })
  const digit = text.match(/(?:^|[^\d])(\d{3,4})(?![\d级])/)
  if (!md && digit && !/^hw-/.test(text)) {
    const code = digit[1], m = +code.slice(0,-2), d = +code.slice(-2)
    if (m && m <= 12 && d && d <= 31) {
      md = m+"·"+d
      text = text.replace(code," ")
    }
  }
  // Keep meaningful names and places separate from descriptors and dates.
  const clean = text.replace(/['‘’"“”]/g,"")
    .replace(/(?:现场图集|现场照片|最新消息|一审宣判|二审宣判|司法报道|法院判决|判决书|开庭|宣判|判决)$/,"")
    .replace(/特别重大|特大|重大|灾害|事故|调查评估报告|调查报告|现场图片|新闻报道|相关报道|案例$|案件$/g," ")
    .replace(/(火灾|爆炸|倒塌|坍塌|垮塌|塌方|滑坡)案$/,"$1")
    .replace(/(?:特大|大)地震/g,"地震")
    .replace(/(\d+(?:\.\d+)?)级/g," $1级 ")
    .replace(/(自建房|地震|台风|火灾|暴雨|洪涝|洪水|山洪|泥石流|山体滑坡|滑坡|塌方|坍塌|倒塌|爆炸|垮塌|洪灾|龙卷风|山火|暴雪|风暴潮|溃坝|海啸|暴洪)/g," $1 ")
    .replace(/[\u00b7•()、,—]/g," ").replace(/\s+/g," ").trim()
  const tokens = clean.split(" ").map(w=>topicFold(w.replace(/^(.{2,})[省市县]$/,"$1")))
    .filter(w=>w && !["大","的","年","现场","相关","新闻","报道"].includes(w))
  return {year, md, clean, tokens}
}

function topicMonthDay(date) {
  const p = date.split("-")
  return (+p[1])+"·"+(+p[2])
}

function topicPlan(input, catalogue) {
  const name = topicName(input)
  const parts = topicParts(name)
  const generic = /^(地震|台风|暴雨|泥石流|洪水|火灾|山火|水灾|洪涝|山洪|滑坡|倒塌|爆炸|坍塌|干旱|事故|报告|调查报告|突发事件|海啸|龙卷风|自然灾害|暴雪|交通事故|灾害)$/
  let broad = !name || !parts.tokens.length || generic.test(topicFold(parts.clean)) || parts.tokens.join("").length < 2
  const candidates = []
  for (const e of catalogue.events) {
    const full = topicFold(name)===topicFold(e.name)
    if (!full && parts.year && !e.date.startsWith(parts.year)) continue
    if (!full && parts.md && topicMonthDay(e.date) !== parts.md) continue
    const names = [e.name, e.query, ...e.aliases].filter(Boolean).map(topicFold)
    const hay = names.concat(topicFold(e.province))
    const exact = names.includes(topicFold(name)) || names.includes(topicFold(parts.clean))
    if (exact || (parts.tokens.length && parts.tokens.every(t=>hay.some(s=>s.includes(t))))) {
      candidates.push({e, exact})
    }
  }
  const exact = candidates.filter(c=>c.exact)
  const best = exact.length ? exact : candidates
  const region=t=>/^(北京|上海|天津|重庆|河北|山西|辽宁|吉林|黑龙江|江苏|浙江|安徽|福建|江西|山东|河南|湖北|湖南|广东|海南|四川|贵州|云南|陕西|甘肃|青海|内蒙古|广西|西藏|宁夏|新疆|香港|澳门|台湾)$/.test(t)
  if (!exact.length && !parts.md && best.length &&
      (parts.tokens.length===1 || parts.tokens.every(t=>generic.test(t)||region(t)||best.every(c=>topicFold(c.e.province).includes(t))))) broad=true
  const event = (!broad || (parts.md && parts.year)) && best.length===1 ? best[0].e : null
  const ambiguous = !event && candidates.length > 1
  const terms = event?.query || parts.clean || name
  return {name, parts, event, broad, ambiguous, terms, choices:best.map(c=>c.e)}
}

function topicClass(kind) {
  if (kind==="图集") return "photo"
  if (kind==="视频") return "video"
  if (kind==="调查报告" || kind==="评估报告") return "report"
  if (kind==="官方通报") return "official"
  if (kind==="法规资料" || kind==="司法材料" || kind==="司法报道") return "law"
  return "press"
}

function topicEvidence(plan, catalogue, live) {
  const {event, parts, terms} = plan
  const accepted = new Map(), withheld = new Map()
  const headline = r=>[r.publisher,r.date.slice(0,10),r.kind,r.title.replace(/\s+/g,"")].join("|")
  const seen=new Set()
  const validSource = row => row && typeof row.title==="string" && row.title.trim() && topicURL(row.url)
  function insert(row, reason="") {
    if (!validSource(row)) return
    const key = topicURL(row.url)
    if (accepted.has(key)) return
    if (reason) {
      withheld.set(key,{...row,reason})
      return
    }
    withheld.delete(key)
    if (seen.has(headline(row))) return
    seen.add(headline(row))
    const judicial = row.kind==="报道" && /一审|二审|宣判|法院|开庭|审判|获刑|判决|起诉|公诉|判刑|入狱|提起诉讼/.test(row.title)
    accepted.set(key,{...row,url:key,kind:judicial?"司法报道":row.kind})
  }
  if (!plan.name || plan.ambiguous || (plan.broad && !event)) return {rows:[],pending:[]}
  const tokens = event?.query ? topicParts(event.query).tokens : parts.tokens
  const day = event?.date
  const md = day ? topicMonthDay(day) : parts.md
  const year = day?.slice(0,4) || parts.year
  const includesDate = title => {
    const m = topicParts(title)
    return md && m.md === md
  }
  const isFollowup = /调查|整改|发布会|评估报告|重建|周年|纪念|宣判|判决|获刑|一审|二审|公诉|起诉|问责|追责|灾后|震后|审判|开庭|恢复|追踪|回顾|披露|还原|受损车/
  function examine(row) {
    if (!validSource(row)) return
    const report = topicClass(row.kind)==="report"
    const title = topicFold(row.title)
    const text = title+" "+topicFold(row.note)
    const test = t => text.includes(t)
    if (!tokens.length || !tokens.every(test) || !tokens.some(t=>title.includes(t))) return
    if (report && !tokens.every(t=>title.includes(t))) return
    const dated = includesDate(row.title)
    const explicit = topicParts(row.title).md
    if (md && explicit && !dated) {
      if (report) return
      return insert(row,"标题中的月日不同")
    }
    if (/谣言|辟谣|不实信息|网传不实/.test(row.title)) return insert(row,"含辟谣或传闻，需核实语境")
    if (day) {
      // An index listing may be much later than the event. Exclude unrelated
      // releases from other years unless the title supports a retrospective.
      const span = (Date.parse(row.date.slice(0,10))-Date.parse(day))/86400000
      const storm = /台风|风暴潮|暴雨|洪涝|山洪/.test(event.name)
      const follow = dated || row.title.includes(year) || isFollowup.test(row.title)
      if (span < (storm ? -14 : -1) || (span>90 && !follow)) {
        return insert(row, "发布日期距案例日期较远")
      }
    } else if (year && !row.date.startsWith(year) && !row.title.includes(year)) {
      return insert(row, "年份需核对")
    } else if (md && !dated && topicMonthDay(row.date.slice(0,10)) !== md) {
      return insert(row, "月日需核对")
    }
    if (!report && !tokens.every(t=>title.includes(t))) return insert(row,"仅摘要包含部分关键词")
    insert(row)
  }
  for (const row of event?.rows || []) insert(row)
  if (live?.terms === terms) {
    for (const desk of Object.values(live.sources).sort((a,b)=>Number(a.failed)-Number(b.failed))) {
      for (const raw of desk.rows) examine({...raw,checked:desk.fetched,retained:desk.failed})
    }
  }
  for (const row of catalogue.reports) examine(row)
  const sort = (a,b) => a.date.localeCompare(b.date) || a.title.localeCompare(b.title,"zh-CN")
  let rows=[...accepted.values()].sort(sort)
  // Multiple years of direct coverage may refer to different incidents.
  // Ask the reader to choose, without guessing an event date from publication dates.
  const years=new Map()
  if(!event && !year) {
    for(const r of rows) {
      if (r.origin!=="检索结果" || isFollowup.test(r.title)) continue
      const y=r.date.slice(0,4)
      if(!years.has(y)) years.set(y,[])
      years.get(y).push(r)
    }
  }
  if(years.size>1 && [...years.values()].some(g=>g.length>=3)) {
    for (const [y,group] of years) {
      if(group.length===1){
        const [r]=group
        withheld.set(r.url,{...r,reason:"另一个年份的孤立报道"})
        seen.delete(headline(r))
        rows=rows.filter(item=>item!==r)
        years.delete(y)
      }
    }
  }
  const choices=years.size>1 ? [...years.keys()].sort().reverse() : []
  return {rows,pending:[...withheld.values()].filter(r=>!seen.has(headline(r))).sort(sort),years:choices}
}

function topicCsv(title, date, rows) {
  const safe = v => {
    let s=String(v ?? "")
    if (/^[\s\uFEFF]*[=+\-@＝＋－＠]/.test(s)) s="'"+s
    return '"'+s.replaceAll('"','""')+'"'
  }
  const table=[["案例名称","站内案例日期","资料时间","时间依据","类别","关键进展","来源","资料题名","原始链接","摘编或搜索摘要","收录方式","读取时间（北京时间）","状态"]]
  for(const r of rows) table.push([title,date,r.date,r.basis,r.kind,r.phase,r.publisher,r.title,r.url,r.note,r.origin,r.checked,
    r.retained?"保留上次结果":r.checked?"本次读取":""])
  return "\uFEFF"+table.map(row=>row.map(safe).join(",")).join("\r\n")+"\r\n"
}
