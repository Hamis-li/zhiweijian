const test=require("node:test")
const assert=require("node:assert/strict")
const {readFileSync}=require("node:fs")
const {execFileSync}=require("node:child_process")
const vm=require("node:vm")
const ctx=vm.createContext({URL})
for (const file of ["topic_model.js","topic_document.js","topic_view.js"]) {
  vm.runInContext(readFileSync(file,"utf8"),ctx,{filename:file})
}
const {topicPlan,topicEvidence,topicName,topicURL,topicClass,topicMoments,topicDocument,topicCsv}=ctx
const data=JSON.parse(execFileSync(process.env.PYTHON||"python",["-B","-X","utf8","-c",
  "from topic_catalog import catalog;import json;print(json.dumps(catalog()))"],{encoding:"utf8"}))
const plan=name=>topicPlan(name,data)
const local=name=>topicEvidence(plan(name),data)
const source=(title,date="2020-03-07",id="a",extra={})=>({title,date,url:"https://example.org/"+id,
  publisher:"新闻社",basis:"发布时间",origin:"检索结果",kind:"报道",note:"",...extra})
const online=(name,rows,terms=plan(name).terms)=>topicEvidence(plan(name),data,{terms,sources:{
  news:{rows,failed:false,fetched:"2026-12-16 10:00"}
}})

test("date, punctuation, location, aliases and terms select the corresponding case",()=>{
  for(const e of data.events) assert.equal(plan(e.date+" "+e.name).event?.id,e.id,e.name)
  for(const [input,id] of [
    ["长沙自建房倒塌案","changsha"],["长沙4·29","changsha"],["２０２２年４月２９日长沙自建房坍塌","changsha"],
    ["20220429 长沙 自建房 倒塌","changsha"],["新余1.24火灾","xinyu"],["广东梅大高速塌方","meida"],
    ["郑州720","hw-007"],["河南郑州“7·20”特大暴雨灾害调查报告","hw-007"],["会宁5.8级地震","huining"],
    ["台风摩羯","hw-015"],["汶川大地震","wenchuan"],["舟曲泥石流","hw-045"]
  ]) assert.equal(plan(input).event?.id,id,input)
  assert.equal(plan("2023 年河北涿州洪水").terms,"河北涿州 洪水")
  assert.equal(plan("泉州欣佳酒店坍塌").event,null)
  assert.ok(local("泉州欣佳酒店坍塌").rows.some(r=>r.kind==="调查报告"))
  assert.ok(local("长沙4·29").rows.some(r=>r.kind==="评估报告"))
  assert.ok(local("梅大高速塌方").rows.some(r=>r.url.endsWith(".pdf")))
})

test("generic or conflicting names never silently select a specific event",()=>{
  for (const input of ["四川地震","北京火灾","地震","长沙","火灾","调查报告"]) {
    const p=plan(input)
    assert.equal(p.event,null,input)
    assert.ok(p.broad||p.ambiguous,input)
    assert.equal(local(input).rows.length,0,input)
  }
  for(const input of ["2010年新余火灾","长沙4·28自建房倒塌","2018年台风摩羯"]) {
    assert.equal(plan(input).event,null,input)
    assert.equal(local(input).rows.length,0,input)
  }
})

test("unknown incidents work without an entry or preset, with scoped news and media",()=>{
  const rows=[
    source("河北涿州洪水消退","2023-08-10","b"),
    source("涿州洪涝一线抢险","2023-08-03","a",{kind:"图集"}),
    source("涿州受困居民转移","2023-08-07","c",{note:"当地洪水逐步消退"}),
    source("其他地区的洪水","2023-08-04","d"),
    source("涿州洪水消退","2021-08-05","e"),
    source("河北涿州洪水消退","2023-08-10","f"),
    source("同一地址另一标题 涿州洪水","2023-08-10","b"),
  ]
  const result=online("2023年涿州洪水",rows)
  assert.deepEqual(Array.from(result.rows,r=>r.url.at(-1)),["a","b"])
  assert.equal(result.pending.length,2)
  assert.equal(online("2023年涿州洪水",rows,"涿州 地震").rows.length,0)
  assert.equal(online("杭州 不存在的逆转飓风案例",rows).rows.length,0)
  assert.equal(online("涿州洪水",rows).years.length,2)
})

test("different incidents, publication dates, conflicting calendar days and later trials",()=>{
  const rows=[
    source("新余煤矿发生火灾","2010-01-09","old"),
    source("新余高新区发生火灾","2024-09-24","other"),
    source("新余‘1·25’火灾","2024-01-25","conflict"),
    source("新余‘1·24’火灾案宣判","2025-02-25","court"),
    source("新余火灾谣言","2024-01-24","claim")
  ]
  const {rows:accepted,pending}=online("新余火灾",rows)
  assert.equal(pending.length,4)
  const trial=accepted.find(r=>r.url.endsWith("/court"))
  assert.equal(trial.kind,"司法报道")
  assert.equal(topicClass(trial.kind),"law")
  const old=online("2010年新余火灾",rows)
  assert.equal(old.rows.length,1)
  assert.equal(old.rows[0].url,rows[0].url)
})

test("an unavailable channel never displaces a fresh duplicate",()=>{
  const p=plan("涿州洪水")
  const rows=[source("河北涿州洪水消退","2023-08-10","b")]
  const result=topicEvidence(p,data,{terms:p.terms,sources:{
    first:{rows,failed:true,fetched:"2026-11-20"},second:{rows,failed:false,fetched:"2026-12-02"}
  }})
  assert.equal(result.rows.length,1)
  assert.equal(result.rows[0].retained,false)
  assert.equal(result.rows[0].checked,"2026-12-02")
})

test("one representative item per stage, CSV and HTML strictly follow the selection",()=>{
  const p=plan("长沙自建房倒塌")
  const {rows}=online(p.name,[source("长沙自建房倒塌事故一审宣判","2024-10-17","court")])
  const picks=topicMoments(rows)
  assert.ok(picks.size<=5 && picks.size>2)
  assert.ok([...picks.values()].includes("调查报告"))
  assert.ok([...picks.values()].includes("司法报道"))
  const kept=rows.filter(r=>picks.has(r.url)).map(r=>({...r,phase:picks.get(r.url)}))
  const removed=rows.filter(r=>!picks.has(r.url))
  assert.ok(removed.length)
  const html=topicDocument(p,kept,"","2026-12-16 12:30")
  const csv=topicCsv(p.name,p.event.date,kept)
  for(const content of [html,csv]) {
    for(const r of kept) assert.ok(content.includes(r.url))
    for(const r of removed) assert.ok(!content.includes(r.url))
    assert.ok(content.includes("司法报道"))
  }
  assert.equal(csv.split("\r\n").length,kept.length+2)
  assert.match(html,/default-src 'none'/)
  assert.doesNotMatch(html,/https:\/\/.*?\.js"/)
  assert.equal((html.match(/<article /g)||[]).length,kept.length)
  assert.equal((html.match(/<script>/g)||[]).length,1)
})

test("quoted lead uses a complete sentence from one included source",()=>{
  const p=plan("长沙自建房倒塌案一审宣判")
  assert.equal(p.event.id,"changsha")
  const line="4月29日12时，长沙一栋自建房发生倒塌。"
  const first=source("长沙自建房发生倒塌","2022-04-29","one",{note:"中新网长沙4月29日电(记者 甲)"+line+"其他…"})
  const skipped=["4月29日，长沙一栋自建房发生倒塌…",
    "5月9日，长沙另一栋自建房发生倒塌。",
    "4月29日，网传长沙一栋自建房发生倒塌。",
    "4月29日，其他地方一栋自建房发生倒塌。"].map((note,i)=>({...first,url:first.url+i,note}))
  assert.equal(ctx.topicLead(p,skipped),null)
  const lead=ctx.topicLead(p,[...skipped,first])
  assert.equal(lead.line,line)
  assert.equal(lead.r.url,first.url)
  assert.match(ctx.topicHeading(p,[first]),/<q>4月29日/)
  assert.equal(ctx.topicHeading(p,skipped).includes(first.note),false)
})

test("a repeated mount on the same element detaches its old listeners",()=>{
  ctx.AbortController=AbortController
  const signals=[]
  const output={innerHTML:""}
  const root={addEventListener:(_,fn,{signal})=>signals.push(signal),removeAttribute:()=>{},
    querySelector:selector=>selector==="#tp-result"?output:null}
  ctx.mountTopic(root,{catalogue:data})
  const count=signals.length
  assert.ok(count>0)
  const release=ctx.mountTopic(root,{catalogue:data})
  assert.ok(signals.slice(0,count).every(s=>s.aborted))
  assert.ok(signals.slice(count).every(s=>!s.aborted))
  release()
  assert.ok(signals.every(s=>s.aborted))
})

test("private inputs, unsafe links, markup and formula cells",()=>{
  for (const q of ["https://example.org", "test@example.org", "手机号13800000000", "电话 138-0000-0000",
                   "123456", "x".repeat(91), "<button>测试</button>"]) assert.equal(topicName(q),"")
  for(const url of ["http://example.org/","javascript:alert(1)","https://localhost/","https://127.0.0.1/",
    "https://user@example.org/","https://site.example/?access_token=secret","https://example.org/a?apikey=fake"])
    assert.equal(topicURL(url,true),"",url)
  assert.equal(topicURL("https://example.org/a?q=public",true),"https://example.org/a?q=public")
  const rows=[source('=HYPERLINK("example")',"","x",{note:"</script><img src=x onerror=bad()>",publisher:" @demo",origin:"手动补充"})]
  const html=topicDocument(plan("测试火灾"),rows,"","生成时间")
  assert.ok(html.includes("&lt;img"))
  assert.ok(!html.includes("<img"))
  assert.match(html,/日期待核/)
  const csv=topicCsv("案例","",rows)
  assert.ok(csv.startsWith("\uFEFF") && csv.includes("'=HYPERLINK") && csv.includes("' @demo"))
})
