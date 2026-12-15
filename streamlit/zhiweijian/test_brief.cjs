// Run with node --test test_brief.cjs. Only built-in Node modules and Python are needed.
const assert = require("node:assert/strict");
const { spawnSync } = require("node:child_process");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { test } = require("node:test");
const vm = require("node:vm");

const source = readFileSync(join(__dirname, "brief.js"), "utf8");
const context = { URL };
vm.runInNewContext(source, context, { filename: "brief.js" });
const { buildBrief } = context;

function fixtures() {
  const script = [
    "import json",
    "from dossiers import DOSSIERS",
    "from zhengzhou_report import REPORT",
    "print(json.dumps([DOSSIERS, REPORT]))"
  ].join("\n");
  for (const python of [process.env.PYTHON, "python", "python3"].filter(Boolean)) {
    const result = spawnSync(python, ["-B", "-X", "utf8", "-c", script], {
      cwd: __dirname, encoding: "utf8", windowsHide: true
    });
    if (result.error?.code === "ENOENT") continue;
    assert.equal(result.status, 0, result.stderr);
    return JSON.parse(result.stdout);
  }
  throw Error("Python is required to load the public fixtures.");
}

const [dossiers, report] = fixtures();
const zhengzhou = dossiers.find(d => d.key === "zhengzhou-2021");
const zhouqu = dossiers.find(d => d.key === "zhouqu-2010");

function includes(html, text) {
  assert.ok(html.includes(text), "Missing " + text);
}

function checkAnchors(html) {
  const ids = Array.from(html.matchAll(/\sid="([^"]+)"/g), m => m[1]);
  const targets = new Set(ids);
  assert.equal(targets.size, ids.length);
  for (const [, href] of html.matchAll(/\shref="([^"]+)"/g)) {
    if (href.startsWith("#")) assert.ok(targets.has(href.slice(1)), href);
    else assert.match(href, /^https?:\/\//);
  }
}

test("one embeddable function, with a bounded selection and no downloads", () => {
  assert.deepEqual(Object.keys(context).sort(), ["URL", "buildBrief"]);
  assert.doesNotMatch(source, /^\s*(?:import|export)\s/m);
  assert.throws(() => buildBrief([], report), /一篇或两篇/);
  assert.throws(() => buildBrief(dossiers, report), /一篇或两篇/);
  assert.throws(() => buildBrief([null], report), /一篇或两篇/);
});

test("each original dossier links every event and finding to its own bibliography", () => {
  const before = JSON.stringify([dossiers, report]);
  for (const d of dossiers) {
    const html = buildBrief([d], report);
    checkAnchors(html);
    for (const text of ['lang="zh-CN"', 'charset="utf-8"', "研究简报", "单案研读",
                        "size:A4 portrait", "@media print", "研究问题", "原始出处",
                        d.title, d.standfirst, d.question, ...d.event_ids]) includes(html, text);
    assert.ok(!/<(?:script|img|iframe|link|object|form)\b/i.test(html));
    for (const s of d.sources) {
      for (const text of [s.title, s.publisher, s.date, s.url]) includes(html, text);
    }
    for (const item of [...d.timeline, ...d.findings]) {
      includes(html, item.text + '<a class="citation" href="#a-s' + (item.source + 1) + '"');
    }
    if (d !== zhengzhou) {
      assert.ok(!html.includes(report.source));
      assert.ok(!html.includes('id="records-1"'));
    }
  }
  assert.equal(JSON.stringify([dossiers, report]), before);
});

test("two cases have distinct anchors, a comparison table and isolated source numbers", () => {
  for (let i = 0; i < dossiers.length; i++) {
    for (const other of dossiers.slice(i + 1)) {
      const html = buildBrief([dossiers[i], other], report);
      checkAnchors(html);
      const table = html.slice(html.indexOf("<table>"), html.indexOf("</table>"));
      for (const text of ["首个节点", "末个节点", "资料与日期", "研究问题", "[甲1]", "[乙1]",
                          dossiers[i].question, other.question]) includes(table, text);
      for (const text of ['href="#a-s1"', 'href="#b-s1"', 'id="a-sources"', 'id="b-sources"']) {
        includes(html, text);
      }
    }
  }
});

test("Zhengzhou preserves both 17:00 records, approximate times and printed-page offsets", () => {
  for (const cases of [[zhengzhou], [zhouqu, zhengzhou]]) {
    const html = buildBrief(cases, report);
    const appendix = html.slice(html.indexOf('<section class="sheet record"'));
    assert.equal(report.events.length, 24);
    assert.equal(report.chapters.length, 6);
    assert.equal((appendix.match(/17:00<\/strong>/g) || []).length, 2);
    assert.equal((appendix.match(/<strong>约 /g) || []).length, 3);
    const rows = [...appendix.matchAll(/<li>([\s\S]*?)<\/li>/g)].map(m => m[1]);
    assert.equal(rows.length, 30);
    [...report.events, ...report.chapters].forEach((entry, n) => {
      for (const text of [entry.title, entry.text, report.source + "#page=" + (entry.page + 2),
                          "正文 " + entry.page + " 页 · PDF " + (entry.page + 2) + " 页"]) {
        includes(rows[n], text);
      }
      if (entry.time) {
        const [day, time] = entry.time.split(" ");
        includes(rows[n], day);
        includes(rows[n], "<strong>" + (entry.approximate ? "约 " : "") + time + "</strong>");
        includes(rows[n], entry.lane);
      }
    });
  }
});

test("untrusted text stays inert and non-public fields are excluded", () => {
  const poison = '"><img src=x onerror=alert(1)></title><script>alert(1)</script>&\\';
  const invalid = [
    "javascript:alert(1)", "data:text/html,x", "file:///etc/hosts", "//untrusted.example",
    "https://user:pw@example.org/x", 'https://example.org/"onclick="alert(1)',
    "https:\\\\bad.example", "https://test.example/\nscript"
  ];
  const fake = {
    key: "zhengzhou-2021", title: poison, standfirst: poison, question: poison,
    event_ids: [poison], library: "PRIVATE-NOTE",
    timeline: [{ text: poison, date: poison, source: 0 }],
    findings: [{ title: poison, text: poison, source: -1 }],
    sources: [...invalid, "https://example.org/x?a=1&b=2", "http://example.org/ok"].map(url =>
      ({ title: poison, date: poison, publisher: poison, url }))
  };
  const bad = { time: poison, lane: poison, title: poison, text: poison, page: poison };
  const html = buildBrief([fake, zhouqu], { source: invalid[0], events: [bad], chapters: [bad] });
  checkAnchors(html);
  for (const text of [...invalid, "PRIVATE-NOTE", "<img", "<script", "#page="]) {
    assert.ok(!html.includes(text), text);
  }
  for (const text of ["&quot;&gt;&lt;img", "出处待核", "页码待核", "Content-Security-Policy",
                      'href="https://example.org/x?a=1&amp;b=2"', 'href="http://example.org/ok"',
                      'rel="noopener noreferrer"']) includes(html, text);
});
