// Run with node --test test_reader.cjs. Fixtures come from the same public Python data.
const assert = require("node:assert/strict")
const { test } = require("node:test")
const { readFileSync } = require("node:fs")
const { spawnSync } = require("node:child_process")
const { join } = require("node:path")
const vm = require("node:vm")

const context = {URL, URLSearchParams}
for(const name of ["reader_model", "reader_home", "reader_photos", "reader_article"]) {
  vm.runInNewContext(readFileSync(join(__dirname,name+".js"),"utf8"),context,{filename:name+".js"})
}
const script=[
  "import json",
  "from dossiers import DOSSIERS",
  "from zhengzhou_report import REPORT",
  "from disaster_history import load_events",
  "from public_routes import EVENT_IDS",
  "from watch_sources import APP",
  "print(json.dumps([DOSSIERS, REPORT, load_events(), EVENT_IDS, APP]))"
].join("\n")
const proc=spawnSync(process.env.PYTHON || "python",["-B","-X","utf8","-c",script],{
  cwd:__dirname, encoding:"utf8", windowsHide:true
})
assert.equal(proc.status,0,proc.stderr)
const [books,report,records,eventIds,app] = JSON.parse(proc.stdout)
const index=context.createArchive(books,records,report)
const first="zhengzhou-2021"

test("two observations at 17:00 retain independent IDs and printed pages",()=>{
  for(const [id,page] of [["0720-1700-rain",3],["0720-1700-metro",13]]) {
    const state=index.initialState("home",first,{section:"timeline",node:id},eventIds)
    assert.equal(index.events[state.event].page,page)
    assert.equal(context.sourcePage(report,page).url,report.source+"#page="+(page+2))
    assert.ok(context.readingLink(app,state,eventIds).endsWith("?case="+first+"&node="+id))
  }
  assert.throws(()=>context.sourcePage(report,0))
  assert.throws(()=>context.sourcePage(report,45))
})

test("a comparison can be reopened without any private search or review state",()=>{
  const state=index.initialState("compare",first,{second:"luding-2022"})
  state.query="private search"
  state.record="private draft"
  state.notes="private text"
  assert.equal(context.readingLink(app,state,eventIds),app+"?case=zhengzhou-2021&compare=luding-2022")
  const duplicate=index.initialState("compare",first,{second:first})
  assert.notEqual(duplicate.first,duplicate.second)
})

test("photos round trip for all dossiers",()=>{
  for(const book of books) {
    const state=index.initialState("home",book.key,{section:"photos"})
    assert.equal(state.section,"现场影像")
    assert.equal(context.readingLink(app,state,eventIds),app+"?case="+book.key+"&section=photos")
    const markup=context.photoSection({data:{photos:{street:"a",morning:"b",extra:"c"}},
      link:(url,label)=>url+label, meta:d=>["",d.title], esc:context.escapeReader, archive:index},book)
    assert.ok(markup.includes("放大查看"))
    assert.match(markup,/图源/)
    assert.doesNotMatch(markup,/src="(?:https?:|undefined)/)
  }
})

test("one article may refer to two source rows, and a time or record is searchable",()=>{
  assert.equal(index.search("舟曲").rows.length,2)
  assert.equal(index.search("舟曲").selected.length,1)
  assert.equal(index.search("hw-007").selected[0].key,first)
  assert.equal(index.search("201.9毫米").selected[0].key,first)
  assert.equal(index.search("地铁五号线 17:00").selected[0].key,first)
  assert.ok(index.search("",2021).rows.every(row=>row.date.startsWith("2021")))
})

test("untrusted lookup input never becomes markup or a public reading link",()=>{
  const state=index.initialState("home")
  state.query='"><img src=x onerror=alert(1)>'
  const home=context.createHome({archive:index,records,dossiers:books,report,state,icon:()=>"",
    link:()=>"",meta:()=>[],esc:context.escapeReader,data:{}})
  assert.doesNotMatch(home.home(),/<img/i)
  assert.match(home.home(),/&lt;img/)
  state.query="会宁地震"
  assert.match(home.home(),/data-do="watch"/)
  state.query="渭南"
  assert.doesNotMatch(home.home(),/data-do="watch"/)
  assert.match(home.home(),/data-do="search"/)
})
