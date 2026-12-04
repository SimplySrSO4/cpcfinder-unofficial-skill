# SPDX-License-Identifier: MIT
"""Resolve city scopes using the Ministry of Education's ordinary higher education roster."""
from collections import Counter
from datetime import date
from html import unescape
import re
from urllib.parse import urljoin, urlsplit, urlunsplit

from finder_http import SourceError, normalize

MOE_HOST = "hudong.moe.gov.cn"
MOE_NOTE = f"https://{MOE_HOST}/school/wcmdata/getNote.jsp?listid=10000101"
MOE_SEARCH = f"https://{MOE_HOST}/qggxmd/"
PROVINCES = frozenset(
    "河北 山西 内蒙古 辽宁 吉林 黑龙江 江苏 浙江 安徽 福建 江西 山东 河南 湖北 湖南 广东 广西 "
    "海南 四川 贵州 云南 西藏 陕西 甘肃 青海 宁夏 新疆 台湾 香港 澳门".split()
)
LEVELS = ("本科", "专科", "全部")
CITY_QUERY = re.compile(
    r"^(?P<city>[\u3400-\u9fff]{2,24}?)(?:的|有哪些|有什么)(?:所有|全部)?"
    r"(?P<level>本科|专科|高职)?(?:大学|学校|院校|高校)$"
)
CITY_INSTITUTIONS = re.compile(
    r"^(?P<city>[\u3400-\u9fff]{2,24}?)(?P<level>本科|专科|高职)?(?:院校|高校)$"
)
COLUMNS = ("序号", "学校名称", "学校标识码", "主管部门", "所在地", "办学层次", "备注")


def is_province(value):
    return value in PROVINCES or value.endswith(("省", "自治区", "特别行政区"))


def city_query(value):
    query = normalize(value).rstrip("？?")
    match = CITY_QUERY.fullmatch(query) or CITY_INSTITUTIONS.fullmatch(query)
    if match:
        return match["city"], "专科" if match["level"] == "高职" else match["level"]
    if query.endswith("市") or is_province(query):
        return query, None
    return None


def official_link(html, current_url, title):
    for href, text in re.findall(r'<a\b[^>]*\bhref=["\']([^"\']+)["\'][^>]*>(.*?)</a\s*>', html, re.I | re.S):
        if normalize(unescape(re.sub(r"<[^>]*>", "", text))) != title:
            continue
        link = urlsplit(urljoin(current_url, unescape(href)))
        if link.hostname in {MOE_HOST, "www.moe.gov.cn"}:
            return urlunsplit(("https", MOE_HOST, link.path, link.query, ""))
    raise SourceError(f"教育部页面未提供「{title}」的可核查链接")


def read_roster(blob):
    try:
        import xlrd
    except ImportError:
        raise SourceError("读取教育部 .xls 名录需要 xlrd，请在当前 Python 环境安装 requirements-city.txt") from None

    try:
        book = xlrd.open_workbook(file_contents=blob, on_demand=True)
        sheet = book.sheet_by_name("全国普通高等学校名单")
        header = next(i for i in range(min(10, sheet.nrows)) if tuple(sheet.row_values(i)[:7]) == COLUMNS)
        schools = []
        province = None
        for i in range(header + 1, sheet.nrows):
            index, name, code, authority, city, level, note = sheet.row_values(i)[:7]
            if not name:
                group = re.fullmatch(r"(.+?)[（(]\d+\s*所[）)]", str(index))
                if group and not any((code, authority, city, level, note)):
                    province = group[1]
                elif any((index, code, authority, city, level, note)):
                    raise ValueError("Unexpected roster row")
                continue
            code = str(int(code)) if isinstance(code, float) and code.is_integer() else str(code).strip()
            if not all((province, name, city)) or level not in LEVELS[:2] or not re.fullmatch(r"\d{10}", code):
                raise ValueError("Invalid institution row")
            schools.append({"name": name.strip(), "code": code, "province": province, "city": city.strip(),
                            "level": level, "authority": authority, "note": note})
        return schools
    except (xlrd.XLRDError, ValueError, KeyError, IndexError, StopIteration):
        raise SourceError("无法读取教育部名录，表格格式可能已更新") from None


def load_roster(read):
    note = read(MOE_NOTE, "text/html").decode("utf-8")
    notice = official_link(note, MOE_NOTE, "查看全文")
    html = read(notice, "text/html").decode("utf-8")
    attachment = official_link(html, notice, "全国普通高等学校名单")
    cutoff = re.search(r"截至\s*(\d{4})年\s*(\d{1,2})月\s*(\d{1,2})日", html)
    count = re.search(r"普通高等学校\s*(\d+)\s*所", html)
    if not cutoff or not count:
        raise SourceError("教育部公告缺少可核查的名录日期或学校总数")
    if not urlsplit(attachment).path.lower().endswith(".xls"):
        raise SourceError("教育部附件格式有变化，请以公告附件为准")
    schools = read_roster(read(attachment, "application/vnd.ms-excel"))
    if len(schools) != int(count[1]) or len({row["code"] for row in schools}) != len(schools):
        raise SourceError("教育部附件学校数量或标识码与公告不符")
    levels = Counter(row["level"] for row in schools)
    for level, pattern in (("本科", r"本科学校\s*(\d+)\s*所"), ("专科", r"专科[）)]?学校\s*(\d+)\s*所")):
        published = re.search(pattern, html)
        if published and levels[level] != int(published[1]):
            raise SourceError("教育部附件的办学层次数量与公告不符")
    return schools, {
        "source": notice, "attachment": attachment,
        "as_of": date(*map(int, cutoff.groups())).isoformat()
    }


def city_keys(city, province):
    short = city[:-1] if city.endswith("市") else city
    return {city, short, province + city, province + short}


def resolve_scope(read, city, level):
    requested = normalize(city).replace(" ", "")
    result = {"query": city, "level": level, "source": MOE_SEARCH}
    if is_province(requested):
        return {**result, "status": "too_broad", "reason": "只提供省份，范围过于模糊。请提供具体城市。"}
    try:
        schools, publication = load_roster(read)
    except (SourceError, ValueError) as err:
        return {**result, "status": "unavailable", "error": str(err)}
    result.update(publication)
    locations = {(row["province"], row["city"]) for row in schools
                 if requested in city_keys(row["city"], row["province"])}
    if not locations:
        return {**result, "status": "unknown_city", "reason": "教育部名录中未匹配到该所在地，请核对城市全称。"}
    if len(locations) != 1:
        return {**result, "status": "ambiguous_city", "locations": sorted(locations),
                "reason": "有多个同名所在地，请补充省份和城市全称。"}
    province, city = locations.pop()
    selected = [row for row in schools if row["province"] == province and row["city"] == city
                and (level == "全部" or row["level"] == level)]
    return {**result, "status": "resolved", "city": city, "province": province,
            "institution_count": len(selected), "institutions": selected}
