// Licensed local images are separate from the editorial illustrations.
// Publisher galleries stay on the publisher site, including their own captions.
function photoSection({data, link, meta, esc, archive}, d) {
  const commons = "https://commons.wikimedia.org/wiki/File:"
  const cc = "https://creativecommons.org/licenses/by-sa/4.0/"
  const nasa = "https://www.nasa.gov/nasa-brand-center/images-and-media/"
  const sources = {
    "zhengzhou-2021":[
      ["2021.07.20 拍摄　/　郑州东站","候车厅里，旅客为什么撑起了伞？","新华社 · 7 月 21 日发布","https://www.news.cn/photo/2021-07/21/c_1127676227.htm"],
      ["2021.07.21 发布　/　河南多地","卫星从上空看到了哪些洪涝迹象？","中国资源卫星应用中心","https://www.sastind.gov.cn/n10086200/n10086344/c10142176/content.html"],
      ["2021.07.22 拍摄　/　郑州市","供水管道的抢修持续到凌晨","新华社 · 7 月 22 日发布","https://www.news.cn/yingjijiuyuan/2021-07/22/c_1211251879.htm"],
      ["2021.07.23 发布　/　河南多地","从被困大巴到山村，消防救援的现场","应急管理部 · 消防救援","https://www.mem.gov.cn/xw/jyll/202107/t20210723_392722.shtml"]
    ],
    "luding-2022":[
      ["2022.09.06 拍摄　/　四川泸定","无人机记录通往磨西镇的公路抢修","新华社 · 9 月 6 日发布","https://www.news.cn/photo/2022-09/06/c_1128980069_6.htm"],
      ["2022.09.06 发布　/　磨西镇","记者从震中发回的救援进展","新华社","https://www.news.cn/local/2022-09/06/c_1128981772.htm"]
    ],
    "jishishan-2023":[
      ["2023.12.19 拍摄　/　甘肃积石山","大河家镇的安置点如何度过第一夜？","新华社 · 12 月 20 日发布","https://www.news.cn/politics/2023-12/20/c_1130036270.htm"],
      ["2023.12.20 发布　/　甘肃积石山","震后十五小时，物资抵达大河村","新华社","https://www.news.cn/2023-12/20/c_1130038394.htm"]
    ]
  }
  const figure = (photo,stamp,title,desc,url,credit,license,terms) => `<figure class="realPhoto">
    <button class="enlarge" data-do="enlarge" aria-label="放大 · ${esc(title)}">
      <img src="${photo}" alt="${esc(title)}" decoding="async"><span>放大查看　⤢</span></button>
    <figcaption><time>${esc(stamp)}</time><h3>${esc(title)}</h3><p>${esc(desc)}</p>
      <small>${esc(credit)} · ${link(url,"图源")} · ${link(license,terms)}</small>
    </figcaption></figure>`
  const isMain = d === archive.lead
  const items = (sources[d.key]||[]).map(([stamp,title,source,url])=>`<article>
      <time>${esc(stamp)}</time><h3>${link(url,title)}</h3><small>${esc(source)}</small></article>`).join("")
  const query = archive.date(d).slice(0,7).replace("-","年")+"月 "+meta(d)[1]
  const locate = `<div class="locate">${link("https://www.bing.com/images/search?q="+encodeURIComponent(query+" 现场"),"找更多图片")}
    ${link("https://www.bing.com/search?q="+encodeURIComponent(query+" 现场 报道"),"搜当时报道")}
    ${isMain ? link(data.extractor+"zhengzhou","对读当时报道与调查结论") : ""}
    <button data-do="reports">查调查报告 →</button></div>`
  let visuals=""
  if(isMain) {
    visuals = `<div class="diptych">
      ${figure(data.photos.street, "2021.07.20　16:59　/　河南郑州", "雨中的护栏与积水",
        "水面漫过道路，远处建筑被雨幕遮挡。时间取自照片页面，拍摄点与气象站的位置不同。",
        commons+"20210720_Zhengzhou_Floods.jpg","Walter Grassroot，Cheetahze 校正及裁切",cc,"CC BY-SA 4.0")}
      ${figure(data.photos.morning, "2021.07.21　/　郑州嵩山北路", "暴雨次日的道路",
        "画面中可以看到路旁倒伏的设施与堆积的杂物。两张照片拍摄地点不同，不能据此估算水位变化。",
        commons+"Damaged_Songshan_Road_in_Zhengzhou_after_Floods.jpg","Wzl19371",cc,"CC BY-SA 4.0")}</div>
      <aside class="photoNote">同一时间段，郑州国家气象站在 16 至 17 时录得降雨 201.9 毫米。
        <button data-do="rainEvent">回到这条观测记录 →</button></aside>`
  }
  const supplementary = {
    "luding-2022":["2022.09.05　/　四川泸定","震中附近的估计震动强度",
      "星号表示震中，颜色对应修订麦加利烈度 MMI。此图使用 USGS 的 M6.6，国内发布为 6.8 级。图示为模型估计，实地破坏情况请对照下方图文。",
      "https://earthquake.usgs.gov/earthquakes/eventpage/us7000i59t/shakemap/intensity",
      "USGS / NEIC · ShakeMap v7","https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits","使用说明"],
    "jishishan-2023":["2023.12.18　/　甘肃积石山","从震动范围回到安置现场",
      "星号表示震中，颜色对应估计烈度 MMI。图内 M5.9 是 USGS 的震级，国内发布为 6.2 级。本版于 2025 年 5 月修订，阅读震后首日的报道时需注意这个时间差。",
      "https://earthquake.usgs.gov/earthquakes/eventpage/us7000ljvg/shakemap/intensity",
      "USGS / NEIC · ShakeMap v11","https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits","使用说明"],
    "zhouqu-2010":["2010.09.07　/　甘肃舟曲","从山地到河谷的两条浅色痕迹",
      "这幅 EO-1 ALI 自然色卫星图拍摄于灾后约一个月。中央云隙里，浅褐色的痕迹呈 Y 形向河谷汇合。查阅原图时可放大辨认沟谷与河道。",
      "https://science.nasa.gov/earth/earth-observatory/landslide-in-zhouqu-china-45773/",
      "NASA Earth Observatory / Jesse Allen 与 Robert Simmon，数据来自 NASA EO-1 团队",nasa,"使用说明"],
    "doksuri-2023":["2023.07.28　/　中国东部","登陆后减弱的台风云系",
      "Aqua 卫星的 MODIS 影像记录了这一天的云系。只凭云的形态无法确定地面各站的降雨量。",
      commons+"Doksuri_2023-07-28_0543Z.jpg","NASA / Aqua MODIS",nasa,"使用说明"],
    "mangkhut-2018":["2018.09.16　/　香港将军澳","水浸现场的绿化带与路缘",
      "画面里道路被积水覆盖，一条绿化带露出水面。照片可以辨认水浸现象，具体的潮位要对照专题中的观测记录。",
      commons+"20180916_Mangkhut_TKO_Flooding.png","Cypp0847",cc,"CC BY-SA 4.0"]
  }
  const extra = data.photos.collection?.[d.key] || data.photos.extra
  if(supplementary[d.key] && extra)
    visuals = `<div class="singlePhoto">${figure(extra,...supplementary[d.key])}</div>`
  return `<div class="line"><h2>${isMain ? "现场与次日" : "影像与报道"}</h2><span class="rule"></span>${locate}</div>
    ${visuals}
    ${items ? `<div class="line"><h2>当时的报道</h2><span class="rule"></span><small>点击题名查看原图及图注</small></div>
    <div class="newsList">${items}</div>` : ""}
    <p class="fine">站外搜索可能混入转发、其他时间或异地图片。请以原始发布者的时间、地点和图注为准。</p>`
}
