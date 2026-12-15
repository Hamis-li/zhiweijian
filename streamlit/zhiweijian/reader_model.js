// Pure functions, shared by Streamlit and the downloadable desktop reader.
function createArchive(dossiers, records, report) {
  const books = new Map(dossiers.map(d => [d.key,d]))
  const index = new Map(records.map(record => [record.id,record]))
  const lead = books.get("zhengzhou-2021")
  const {events} = report
  const lanes = ["全部",...new Set(events.map(event => event.lane))]
  const nodes = lane => events.flatMap((event,i) => lane === "全部" || lane === event.lane ? [i] : [])
  const annual = new Map()
  for (const record of records) {
    const year = Number(record.date.slice(0,4))
    annual.set(year, (annual.get(year) || 0) + 1)
  }
  const first = Math.min(...annual.keys()), last = Math.max(...annual.keys())
  const years = Array.from({length:last-first+1}, (_,i) => [first+i, annual.get(first+i) || 0])
  const max = Math.max(...annual.values())
  const date = d => index.get(d.event_ids[0]).date
  const normalize = s => String(s).normalize("NFKC").toLowerCase().replace(/[‘’“”'"]/g, "")
  const catalogue = records.map(r => [r, normalize([r.name,r.id,r.date,r.category,r.subtype,
    r.province,r.source].join(" "))])
  const articles = dossiers.map(d => [d, normalize([d.title,d.standfirst,d.question,
    ...d.findings.flatMap(x => [x.title,x.text]),...d.timeline.flatMap(t => [t.text,t.date]),
    ...d.sources.flatMap(s => [s.title,s.publisher]),
    ...(d===lead ? [...events,...report.chapters].flatMap(e => [e.time,e.lane,e.title,e.text]) : [])
  ].join(" "))])
  function search(input,year=null) {
    const terms = normalize(input).trim().split(/\s+/)
    const matches = text => terms.every(t => text.includes(t))
    const rows = catalogue.filter(([r,text]) => (year == null || Number(r.date.slice(0,4)) === year)
      && matches(text)).map(([r]) => r).sort((a,b) => b.date.localeCompare(a.date) || a.id.localeCompare(b.id))
    const ids = new Set(rows.map(r => r.id))
    const selected = articles.filter(([d,text]) => d.event_ids.some(id => ids.has(id))
      || (year == null && matches(text))).map(([d]) => d)
    return {rows,selected}
  }
  function initialState(view,key,location={},eventIds=[]) {
    const first = books.has(key) ? key : lead.key
    const other = location.second
    const selected = eventIds.indexOf(location.node)
    return {
      mode:view === "compare" ? "compare" : books.has(key) ? "read" : "home",
      first, second:books.has(other) && other !== first ? other : dossiers.find(d => d.key !== first).key,
      query:"",year:null,all:false,lane:"全部",section:sectionsById.get(location.section) || "时间线",record:null,
      event:selected >= 0 ? selected : Math.max(0,events.findIndex(e => e.time === "2021-07-20 16:01")),
    }
  }
  return {books,index,lead,events,lanes,nodes,years,max,date,search,initialState}
}

function escapeReader(s) {
  const entities = {"&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;"}
  return String(s ?? "").replace(/[&<>"']/g, c => entities[c])
}

function sourcePage(report,page) {
  if (!Number.isInteger(page) || page < 1 || page > 44) throw RangeError("报告正文页码不正确")
  return {url:report.source+"#page="+(page+2), label:"正文第 "+page+" 页 · PDF 第 "+(page+2)+" 页"}
}


const sectionsById = new Map([
  ["timeline","时间线"],["rain","降雨与损失"],["findings","调查分析"],
  ["photos","现场影像"],["course","事件全程"],["sources","资料出处"]
])

function readingLink(base,state,eventIds) {
  const url = new URL(base)
  const params = new URLSearchParams({case:state.first})
  if (state.mode === "compare") params.set("compare",state.second)
  else if (state.section === "时间线" && eventIds[state.event]) params.set("node",eventIds[state.event])
  else {
    const id = [...sectionsById].find(([,name])=>name===state.section)?.[0]
    if(id) params.set("section",id)
  }
  url.search = params.toString()
  return url.href
}
