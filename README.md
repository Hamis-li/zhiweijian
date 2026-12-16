# 知危鉴　｜　灾害调查与复盘

[**进入在线工作台**](https://zhiweijian-4htwmwawbylnwo4jdnfuvn.streamlit.app/)　·　[**下载离线版 ZIP**](https://github.com/Hamis-li/zhiweijian/archive/refs/heads/main.zip)　·　[**查看应用源码**](streamlit/zhiweijian/)　·　[设计与调研](docs/产品顶层设计.md)　·　[数据与署名](docs/资料与影像.md)　·　[运行与部署](GIT_PUSH.md)

从一张现场照片、一段通报或一次观测出发，追到原文、原页和统计时点。为电脑浏览器设计，公开资料无需登录。平台用于资料研读与教学，紧急情况请以主管部门的最新发布为准。

[![知危鉴桌面工作台，含会宁地震跟踪和郑州暴雨专题](docs/desk.png)](https://zhiweijian-4htwmwawbylnwo4jdnfuvn.streamlit.app/)

## 输入案例名，生成一份有出处的专题

在[研究首页](https://zhiweijian-4htwmwawbylnwo4jdnfuvn.streamlit.app/)输入 **泉州欣佳酒店坍塌**，按回车。也可以[直接打开生成专题](https://zhiweijian-4htwmwawbylnwo4jdnfuvn.streamlit.app/?story=build)，换成 **2023年河北涿州洪水** 或其他公开事件。没有预先编写过的案例也能查。

1. **确定事件。** 输入地点和发生的事，必要时补充年份。输入“四川地震”时可先点选具体事件。输入过程中只筛选本地记录，勾选「联网查找」并提交后才向央视网和中国新闻网发送检索词，同时读取应急管理部的调查目录。
2. **核对进展。** 先看「关键进展」，再按图集、视频、调查与评估、法规与司法等分类回到原文。以长沙为例，可以对照[调查报告公布消息](https://www.mem.gov.cn/xw/bndt/202305/t20230521_451393.shtml)和后来的[一审报道](https://www.chinanews.com.cn/sh/2024/10-17/10303077.shtml)。查看媒体如何转述审判时，应把报道和裁判文书分开使用。
3. **保存选材。** 移出误匹配，核对待选条目，按需补充公开网址。HTML 简报和 CSV 出处表都按当前筛选导出。简报可离线再筛选、打印。更换案例前请先保存，个人摘记不会自动写入仓库。

[![按名称生成的长沙自建房倒塌专题，包含新闻摘录、现场图集、调查与司法报道](docs/topic.png)](https://zhiweijian-4htwmwawbylnwo4jdnfuvn.streamlit.app/?story=build)

截图是一次检索的结果，来源可用性和返回条数会变化。查询只覆盖部分公开栏目。事件日期与报道日期分别标识，影像请在原发布页查看。请勿输入个人信息。[查看匹配与核对规则](docs/案例专题生成.md)

## 不联网也能展示

- **从 GitHub 下载**　[下载项目 ZIP](https://github.com/Hamis-li/zhiweijian/archive/refs/heads/main.zip)，完整解压后双击 `streamlit/zhiweijian/desktop.html`。保留文件旁的 `art` 目录、脚本和样式表。可在电脑浏览器直接阅读，无需安装 Python。
- **从 Streamlit 下载**　在研究首页点击侧栏「下载离线演示」，得到约 4.9 MB 的单个 HTML 文件。可带到另一台电脑单独打开。

两个版本都可以检索 71 条编纂记录、阅读 6 篇专题、放大现场影像和会宁烈度图、查看 12 条会宁地震摘编、筛选 4 份调查报告出处和导出双案简报。文件内没有个人待审记录。离线版不会刷新，也没有内置外站的全文、视频或 PDF，打开原站、在线图层和最新通报需要网络。

离线阅读版也有「生成案例专题」。可以从内置资料及 41 条历史调查和评估报告索引中查找，或补充公开链接。要查询新报道，请回到联网版。

## 两种读法

### 追踪一场正在发展的事件

[**甘肃会宁地震**](https://zhiweijian-4htwmwawbylnwo4jdnfuvn.streamlit.app/?story=huining-2026)　·　[继续查通报](https://zhiweijian-4htwmwawbylnwo4jdnfuvn.streamlit.app/?story=updates)　·　[查其他事件](https://zhiweijian-4htwmwawbylnwo4jdnfuvn.streamlit.app/?story=search)

2026 年 12 月 14 日，会宁县发生地震。先核对国内测定参数和 USGS 事件编号，再打开[新华社现场图集](https://www.news.cn/politics/20261215/2212cf89a2fe44ca956d9df29a98130b/c.html)看安置点的通信、供电和生活情况。不同地区的图注分开阅读。应急管理部提到的帐篷与床铺数，统计对象是[通报明确列出的救援队伍](https://www.mem.gov.cn/xw/yjglbgzdt/202612/t20261215_742858.shtml)。

在「通报与报道」页面，每 10 分钟检查应急管理部、甘肃省地震局和[中新网甘肃](https://www.gs.chinanews.com.cn/)的公开栏目。可以手动刷新，查看来源、最近成功读取时间和新匹配的标题。页面关闭后停止检查。检索其他地名时，可主动前往站外找新闻、图片与政府通报。

**保存一期跟踪简报**　打开[通报与报道](https://zhiweijian-4htwmwawbylnwo4jdnfuvn.streamlit.app/?story=updates)，点「下载跟踪简报」。在浏览器打开下载的 HTML，选「图集」，搜索“柳家岔村 航拍”即可定位现场图文。也可筛选视频、打印当前结果或下载出处 CSV。文件只保留生成时的标题、摘编、日期依据、来源状态和原文链接，不会自动刷新。图片、视频与全文请联网查看发布方页面。

<details>
<summary>查看按图集筛选的简报样例</summary>

![知危鉴简报，按图集筛选后查看三个拍摄现场的报道，数量以下载当时为准](docs/brief.png)

</details>

<details>
<summary><b>直接在 GitHub 读现场记录与原文</b>　｜　摘编至 2026 年 12 月 16 日</summary>

| 现场 | 读图和核对的重点 |
| --- | --- |
| [救治、安置与基础设施 · 央视网视频](https://news.cctv.com/2026/12/16/ARTIWtxkBP96ZxK0Og8xrLVx261215.shtml) | 12 月 16 日凌晨发布，回顾的是 14 日晚至 15 日的情况 |
| [柳家岔村安置点 · 中新网甘肃航拍](https://www.gs.chinanews.com.cn/news/2026/12-15/398898.shtml) | 15 日的航拍展示安置点的空间布置，图注中的调拨总量涉及多个地方 |
| [震区村道 · 央视网](https://news.cctv.com/2026/12/15/ARTI1AUAzs1aqKrOrZY7JRNw261215.shtml) | 15 日 14 时的记录只对应报道明确列出的道路和时点 |
| [老君坡镇谢家岔村 · 新华社视频](https://www.news.cn/politics/20261215/92105aac9b504a4e80b6c64462ee9af8/c.html) | 15 日下午安置点已搭起 4 间板房。100 间是预期总量 |
| [会宁县柳家岔村 · 新华社视频](https://www.news.cn/20261215/6b45502de493409d94b38282e76b531d/c.html) | 雨雪一度影响运输。15 日记者记录到物资进村、开始发放 |
| [静宁县 · 新华网图集](https://www.news.cn/photo/20261215/43f4a7a07dd5475dab76c098ea84758c/c.html) | 首张的货车从静宁县出发，拍摄地与物资目的地不同 |
| [甘肃省地震局工作通报](https://www.gsdzj.gov.cn/info/1026/30731.htm) | 截至 15 日 11 时的余震统计，此后需查该局后续通报 |
| [国内测定消息](https://www.news.cn/politics/20261214/4a6b51a8da554b37ae96e644cf9299b7/c.html) · [USGS 估计烈度图](streamlit/zhiweijian/art/huining-usgs-v5.jpg) | 同一次地震，两家机构的参数各自保留。图件署名 USGS / NEIC，ShakeMap v5，图上时刻为 UTC |

后续公开资料可查[甘肃省地震局](https://www.gsdzj.gov.cn/)与[应急管理部](https://www.mem.gov.cn/xw/yjglbgzdt/)。

</details>

[![会宁地震参数与现场图集，右侧为 USGS 估计烈度图](docs/event.png)](https://zhiweijian-4htwmwawbylnwo4jdnfuvn.streamlit.app/?story=huining-2026)

### 用当时的影像对照事后的调查

[**郑州“7·20”现场影像**](https://zhiweijian-4htwmwawbylnwo4jdnfuvn.streamlit.app/?case=zhengzhou-2021&section=photos)　·　[调查报告目录](https://zhiweijian-4htwmwawbylnwo4jdnfuvn.streamlit.app/?story=reports)　·　[国务院灾害调查组报告 PDF](https://www.mem.gov.cn/gk/sgcc/tbzdsgdcbg/202201/P020220121639049697767.pdf)

照片页面标注的时间是 2021 年 7 月 20 日 16 时 59 分。此时郑州国家气象站正在记录怎样的降雨？打开[17 时雨量记录](https://zhiweijian-4htwmwawbylnwo4jdnfuvn.streamlit.app/?case=zhengzhou-2021&node=0720-1700-rain)，再切到[约 17 时的地铁记录](https://zhiweijian-4htwmwawbylnwo4jdnfuvn.streamlit.app/?case=zhengzhou-2021&node=0720-1700-metro)。两个时刻对应不同地点、时间精度和报告页码。专题保留 5 条线、24 个节点和 6 项调查分析。

[![郑州暴雨当天与次日的两个现场，照片作者 Walter Grassroot 与 Wzl19371，CC BY-SA 4.0](docs/photos.png)](https://zhiweijian-4htwmwawbylnwo4jdnfuvn.streamlit.app/?case=zhengzhou-2021&section=photos)

照片来自 [Walter Grassroot 的郑州洪涝记录](https://commons.wikimedia.org/wiki/File:20210720_Zhengzhou_Floods.jpg)和 [Wzl19371 拍摄的嵩山北路](https://commons.wikimedia.org/wiki/File:Damaged_Songshan_Road_in_Zhengzhou_after_Floods.jpg)，遵循 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)。首图为专题插画。图件署名和版本见[影像说明](docs/资料与影像.md)。

<details>
<summary><b>直接对读郑州现场、当时报道和报告原页</b>　｜　2021 年 7 月 20 日前后</summary>

| [7 月 20 日 16:59 的街面](streamlit/zhiweijian/art/zhengzhou-20210720.jpg) | [7 月 21 日的嵩山北路](streamlit/zhiweijian/art/zhengzhou-songshan.jpg) |
| --- | --- |
| ![雨中的道路积水与护栏](streamlit/zhiweijian/art/zhengzhou-20210720.jpg) | ![次日嵩山北路路边的杂物](streamlit/zhiweijian/art/zhengzhou-songshan.jpg) |
| Walter Grassroot 摄，Cheetahze 校正及裁切，CC BY-SA 4.0 | Wzl19371 摄，CC BY-SA 4.0 |

这两张照片来自不同地点。照片可呈现可见的积水与道路状况。雨量应查[气象站的时段记录，正文第 3 页](https://www.mem.gov.cn/gk/sgcc/tbzdsgdcbg/202201/P020220121639049697767.pdf#page=5)。同一时段的[地铁记录见正文第 13 页](https://www.mem.gov.cn/gk/sgcc/tbzdsgdcbg/202201/P020220121639049697767.pdf#page=15)。若浏览器没有自动定位，分别跳到 PDF 文件第 5、15 页。

另一个拍摄点见[新华社的郑州东站图集](https://www.news.cn/photo/2021-07/21/c_1127676227.htm)。对照[救援记录](https://www.mem.gov.cn/xw/jyll/202107/t20210723_392722.shtml)时，请分别确认图片日期与发布日。

</details>

## 可以带走什么

| 入口 | 可操作的内容 |
| --- | --- |
| [按名称生成专题](https://zhiweijian-4htwmwawbylnwo4jdnfuvn.streamlit.app/?story=build) | 输入公开事件名称，核对报道、影像和调查材料，下载所选资料的 HTML 简报或 CSV 出处表 |
| [双案对照](https://zhiweijian-4htwmwawbylnwo4jdnfuvn.streamlit.app/?case=zhouqu-2010&compare=jishishan-2023) | 从 6 篇专题中选择两篇，比较经过和来源，导出可打印的 HTML 简报。专题、影像和时间节点可生成单独的公开链接 |
| 案例检索 | 按地名、灾种、日期或编号检索 71 条编纂记录。搜索“舟曲”可以核对同一事件的两条出处 |
| [调查报告](https://zhiweijian-4htwmwawbylnwo4jdnfuvn.streamlit.app/?story=reports) | 按地点、类型或发布年份过滤应急管理部目录，下载带原始链接的 CSV |
| 地震目录与态势地图 | 查 USGS 近七日目录，或手动切换为 15,407 条历史样本。筛选后下载 CSV 或 GeoJSON。仅有历史日期时不会冒充实时监测 |
| [材料工作台](https://zhiweijian-4htwmwawbylnwo4jdnfuvn.streamlit.app/?workspace=review) | 从[案例资料助手](https://zhihu-disaster-case-extractor-kqojwnlr7fdrzhesgew7ma.streamlit.app/?mode=reports&event=zhengzhou)导入待审 JSON。逐条核对，可撤回、导出审核回执及保存加密备份 |

**资料范围**　历史地震样本覆盖 2000-01-01 至 2026-10-26（UTC），东经 70°–140°、北纬 15°–55°，M≥4.5。记录数受收录范围和多来源影响。缺失不按零统计。新闻链接和栏目检索不保证穷尽，发布日期与发生时间请分别核对。

## 本机运行

在仓库根目录执行以下命令。可使用 Python 3.12 和独立虚拟环境。

```bash
python -m pip install -r streamlit/zhiweijian/requirements.txt
python -m streamlit run streamlit/zhiweijian/app.py
```

[应用说明](streamlit/zhiweijian/README.md)列出了测试、材料处理和备份方式。[技术结构](docs/ARCHITECTURE.md)说明数据来源、缓存和旧版示例的边界。网页在当前会话内处理上传材料，请勿上传身份信息、授权链接或未公开报告。搜索词和个人审核说明不会写入公开简报或分享链接。
