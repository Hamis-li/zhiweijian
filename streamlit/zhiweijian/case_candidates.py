"""Conservative, offline hints for manual review. Never approve or merge records."""
from datetime import date
import re
from unicodedata import normalize


# Place names from the local catalogue, without province names. The presence of a
# province by itself cannot identify an event. No geocoding or private-text cache.
_PROVINCE = re.compile("|".join((
    "北京 天津 河北 山西 内蒙古 辽宁 吉林 黑龙江 上海 江苏 浙江 安徽 福建 江西 山东 河南 湖北 湖南 "
    "广东 广西 海南 重庆 四川 贵州 云南 西藏 陕西 甘肃 青海 宁夏 新疆 台湾 香港 澳门"
).split()))
_SITE = re.compile("|".join((
    "永吉 都江堰 长江中下游 寿光 长江流域 郑州 京津冀 湛江 台山 温岭 舟山 晋江 珠海 文昌 "
    "平顶山 广州 通辽 盐城 阜宁 南通 苏州 吴江 盛泽 玉树 盈江 芦山 岷县 漳县 鲁甸 景谷 "
    "九寨沟 长宁 漾濞 玛多 门源 泸定 积石山 乌什 舟曲 深圳 光明新区 茂县 新磨村 纳雍 普洒村 "
    "乡宁 枣岭乡 水城 鸡场镇 恩施 沙子坝 镇雄 凉水村 余姚 杭锦旗 奎素 洪洞 曲亭水库 漠河 "
    "哈密 射月沟水库 莫力达瓦旗 永安水库 新发水库 南宁 横州 六蓝水库 门头沟 武汉"
).split()))
# Support an explicit site in a new, manually created event, e.g. 青禾社区暴雨.
_LOCAL = re.compile(r"[\u4e00-\u9fff]{2,5}(?:社区|自治县|街道|水库|县|村|镇|乡|旗)")
_STORM = re.compile(r"""台风['"‘“「]([\u4e00-\u9fff]{2,8})['"’”」]|"""
                    r"""['"‘“「]([\u4e00-\u9fff]{2,8})['"’”」]残余环流""")
_HAZARDS = {
    "暴雨": ("强降雨", "强降水", "极端降雨"), "洪水": ("洪涝", "洪灾"),
    "泥石流": (), "山洪": (), "地震": (), "滑坡": ("山体滑塌",), "崩塌": (),
    "台风": (), "风暴潮": (), "海冰": (), "赤潮": (), "干旱": ("旱灾", "夏旱", "伏旱"),
    "寒潮": (), "暴雪": (), "龙卷风": (), "大风": (), "冰雹": (), "高温": ("热浪",),
    "霜冻": (), "沙尘暴": (), "溃坝": ("垮坝",), "凌汛": (),
}
_ALIASES = {word: key for key, group in _HAZARDS.items() for word in (key, *group)}
_HAZARD = re.compile("|".join(sorted(_ALIASES, key=len, reverse=True)))
_DAY = re.compile(r"(?<!\d)(\d{4})(?:年|[./-])(\d{1,2})(?:月|[./-])(\d{1,2})(?!\d)")
_YEAR_MONTH = re.compile(r"(?<!\d)(\d{4})年(\d{1,2})月(?!\d)")
_MONTH_DAY = re.compile(r"(?<!\d)(\d{1,2})(?:月|·)(\d{1,2})(?!\d)")
_YEAR = re.compile(r"(?<!\d)(\d{4})年(?!来|以来|前|至今)")
_MAGNITUDE = re.compile(r"(?<![\d.])(\d(?:\.\d+)?)级地震")
_UNCERTAIN = re.compile("演练|假设|模拟|未发生|没有发生|不实消息|辟谣")
_QUANTITY = re.compile(r"[0-9一二三四五六七八九十百千万]{1,12}(?:人|户|公里|米|毫米|处|座|栋|辆|次|小时)")
_GENERIC = re.compile(
    r"[^\u4e00-\u9fff]|[年月日]|地区|自然|灾害|事件|特大|极端|重大|严重|案例|复盘|报告|"
    r"通报|发生|全国|局地|本次|情况|记录|风险|防范|应急|救援|预警|强烈|复核|有关|最近|近日|其他|示例")


def _text(value):
    return re.sub(r"\s+", "", normalize("NFKC", value))


def _hazards(text):
    return {_ALIASES[m] for m in _HAZARD.findall(text)}


def _dates(text):
    days, partial, invalid = set(), set(), False
    years = {int(y) for y in _YEAR.findall(text)}
    months = set()
    for year, month in _YEAR_MONTH.findall(text):
        if 1 <= int(month) <= 12:
            months.add((int(year), int(month)))
        else:
            invalid = True
    for year, month, day in _DAY.findall(text):
        years.add(int(year))
        try:
            days.add(date(int(year), int(month), int(day)))
        except ValueError:
            invalid = True
    for month, day in _MONTH_DAY.findall(text):
        if int(month) > 12 and f"{month}·{day}" in text:
            continue  # e.g. 23·7 abbreviates a year and month in the catalogue.
        try:
            d = date(2000, int(month), int(day))
            partial.add((d.month, d.day))
        except ValueError:
            invalid = True
    months.update((d.year, d.month) for d in days)
    return days, partial, years, months, invalid


def _quotes(material):
    # Ignore short boilerplate and preserve numbers, negation and punctuation.
    for point in material["evidence"]:
        quote = _text(point["quote"])
        letters = re.findall(r"[a-zA-Z\u4e00-\u9fff]", quote)
        if len(letters) >= 12 and len(set(letters)) >= 8:
            yield quote


def _storm(name, fields):
    match = _STORM.search(name)
    if not match:
        return None
    label = match[1] or match[2]
    # 山竹、彩虹、烟花等常用词须有紧邻的台风语境。
    for field in fields:
        if label not in field:
            continue
        phrase = re.sub(r"""['"‘“「’”」]|第\d+号""", "", field)
        if len(label) >= 3 or "台风" + label in phrase or any(
                label + suffix in phrase for suffix in ("台风", "登陆", "风暴潮", "残余环流")):
            return label
    return None


def suggest_targets(material, events, limit=5):
    """Rank event IDs for a validated material. Only titles and direct quotes are inputs.

    Dates, provinces and hazard types constrain the shortlist. A shared quotation
    must come from material already linked by a reviewer. Each catalogue record
    retains its own ID, including multiple publications about the same disaster.
    """
    if limit <= 0:
        return []
    events = tuple(events)
    fields = [_text(material["title"]), *(_text(p["quote"]) for p in material["evidence"])]
    text = "\n".join(fields)
    days, partial, years, months, invalid = _dates(text)
    places = set(_PROVINCE.findall(text))
    sites = set(_SITE.findall(text))
    if re.match(r"(?:19|20)\d{2}", fields[0]) and (
            _SITE.match(fields[0], 4) or _PROVINCE.match(fields[0], 4)):
        years.add(int(fields[0][:4]))
    magnitudes = {float(v) for v in _MAGNITUDE.findall(text)}
    field_hazards = [(s, _hazards(s)) for s in re.split(r"[\n。；;！？!?]", text) if s]
    title_hazards = _hazards(fields[0])
    quotes = set(_quotes(material))
    named_storm = any(_storm(_text(e["name"]), fields) for e in events) or _STORM.search(text)
    ranked = []

    for event in events:
        when = date.fromisoformat(event["date"])
        province = _PROVINCE.match(event["province"])
        name = _text(event["name"])
        if (days and when not in days) or (years and when.year not in years):
            continue
        if not days and months and (when.year, when.month) not in months:
            continue
        if not days and partial and (when.month, when.day) not in partial:
            continue
        if province and places and province[0] not in places:
            continue
        magnitude = _MAGNITUDE.search(name)
        if magnitude and magnitudes and float(magnitude[1]) not in magnitudes:
            continue

        conflicts, reasons = [], []
        event_sites = set(_SITE.findall(name))
        local_name = _PROVINCE.sub(" ", name).removeprefix(" 省").strip()
        event_sites.update(_LOCAL.findall(local_name))
        quake = re.match(r"([\u4e00-\u9fff]{2,5})\d(?:\.\d+)?级地震", local_name)
        if quake and len(_GENERIC.sub("", quake[1])) >= 2:
            event_sites.add(quake[1])
        storm = _storm(name, fields)
        if named_storm and _STORM.search(name) and not storm:
            continue
        matching_sites = {site for site in event_sites if site in text}
        if sites and event_sites and not matching_sites:
            continue
        if storm:
            reasons.append(f"同名台风「{storm}」")
        kinds = _hazards(name) | _hazards(event.get("subtype") or "")
        if "泥石流" in kinds:
            kinds.discard("山洪")
        # Nearby words in one field are stronger evidence than unrelated
        # references in two separate quotations.
        pairs = [(site, h) for site in matching_sites for field, hazards in field_hazards
                 if site in field for h in kinds & hazards]
        if pairs:
            site, hazard = min(pairs, key=lambda p: (-len(p[0]), p))
            reasons.append(f"同段提及{site}和{hazard}")
        elif (matching_sites and len(days) == 1 and len(places) <= 1
              and not sites - event_sites and not invalid):
            # Never build a place-hazard pair from two unrelated quotations.
            for quote in fields[1:]:
                if not _DAY.search(fields[0]) and not _DAY.search(quote):
                    continue
                if ((any(s in fields[0] for s in matching_sites) and kinds & _hazards(quote))
                        or (any(s in quote for s in matching_sites) and kinds & title_hazards)):
                    reasons.append("标题和引文分别提供地点与灾种")
                    break
        # Beijing's 7·21 storm is named for the day. Beijing + rain alone is weak.
        if not event_sites and province and places and _MONTH_DAY.search(name) and (days or partial):
            if any(province[0] in field and kinds & hazards for field, hazards in field_hazards):
                reasons.append("名称中的月日、地区与灾种相符")
        # Require distinctive words beyond location, date and generic disaster terms.
        core = _HAZARD.sub("", _PROVINCE.sub("", name))
        core = _GENERIC.sub("", core)
        if len(name) >= 4 and len(core) >= 2 and name in text:
            reasons.append("材料含完整事件名称")
        if quotes and any(q in quotes and (reasons or matching_sites or days or _QUANTITY.search(q))
                          for source in event.get("sources", ()) for q in _quotes(source["material"])):
            reasons.append("与已关联材料有相同长引文")
            conflicts.append("引文可能转引自同一出处")
        if not reasons:
            continue
        if days:
            reasons.append("日期相符 " + when.isoformat())
        elif years:
            reasons.append(f"年份相符 {when.year}")
        if province and places:
            reasons.append(f"地区相符 {province[0]}")
        if invalid or len(days) > 1 or len(partial) > 1 or len(years) > 1 or len(months) > 1:
            conflicts.append("日期无效或有多处日期，请核对事发时间")
        if len(places) > 1 or (matching_sites and sites - event_sites):
            conflicts.append("材料提到多个地区，请核对事发地")
        elif sites and not matching_sites:
            conflicts.append("记录名称中未找到材料提及的地点，请核对事发地")
        if _UNCERTAIN.search(text):
            conflicts.append("含演练、假设或否定表述，请核实语境")
        hint = {"id": event["id"], "reasons": reasons, "conflicts": conflicts}
        ranked.append((len(conflicts), -len(reasons), event["date"], event["id"], hint))
    ranked.sort(key=lambda item: item[:-1])
    return [item[-1] for item in ranked[:limit]]
