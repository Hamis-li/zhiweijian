# 知危鉴 · 灾害风险预警与案例复盘（Streamlit 版）

**主品牌**：知危鉴 ZhiWeiJian　**子品牌**： 案例复盘（应急案例智能处理助手）

面向应急管理的灾害风险预警与案例复盘平台：
- ⚡ **实时天气数据获取**：Open-Meteo 在线 API（温度/风速/降水），支持城市在线搜索，在线数据整合展示。
- 🗺 **在线态势地图**：可单独开关 USGS 地震、历史台风轨迹和隐患点图层。
- **历史灾害对比**：按时段、灾害大类筛选编纂记录，可补充 USGS 历史地震，按省比较两个时段的记录数。
- 🔍 **在线搜索与在线数据整合**：关键词检索，导出 CSV。

## 快速运行

在 Streamlit Community Cloud 中选择 `Hamis-li/zhiweijian` 的 `main` 分支，入口文件填 `streamlit/zhiweijian/app.py`。依赖清单位于入口文件所在目录，云端主题配置位于仓库根目录下的 `.streamlit/config.toml`。

在线搜索、地图和天气页可定时刷新当前视图。成功的周报和天气查询会缓存 10 分钟。地图只拉取已启用图层需要的数据，关闭地震和隐患点两层即可跳过 USGS 查询。城市定位失败时请核对地名并重试。

在本机从仓库根目录运行以下命令。

```bash
python -m pip install -r streamlit/zhiweijian/requirements.txt
python -m streamlit run streamlit/zhiweijian/app.py
# 打开 http://localhost:8501
```

离线测试可在仓库根目录执行 `python -m unittest discover -s streamlit/zhiweijian -v`。

## 数据源（全部免密钥、可直接运行）
| 数据 | API | 说明 |
|---|---|---|
| 实时天气 | `https://api.open-meteo.com/v1/forecast?latitude=39.9&longitude=116.4&current=temperature_2m,wind_speed_10m,wind_direction_10m,precipitation,relative_humidity_2m&timezone=auto&wind_speed_unit=ms` | 摄氏度、米每秒、毫米、相对湿度 |
| 城市地理编码 | `https://geocoding-api.open-meteo.com/v1/search?name=Beijing&count=1&language=zh` | 在线城市搜索 |
| 历史地震 | `https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_week.geojson` | 真实、带经纬度/震级/时间 |
| 中国地图底图 | `https://geo.datav.aliyun.com/areas_v3/bound/100000_full.json` | ECharts/folium 用 |

## 目录
```
zhiweijian/
├─ app.py              # Streamlit 入口
├─ data_online.py      # 周报、台风、地理编码与天气
├─ disaster_history.py # 编纂记录与历史地震查询
├─ viz_academic.py     # 历史灾害统计与地图
├─ requirements.txt
└─ README.md
```

更多统计口径与回放说明见[数据来源与更新机制](../../发布文档/数据来源与更新机制.md)。
