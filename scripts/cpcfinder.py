#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Query public XCPC results and look for auxiliary Lanqiao Cup leads."""
import argparse
from collections import Counter
import json
import re
import sys
from urllib.parse import urlencode, urlsplit
from uuid import UUID

from finder_http import PublicData, SourceError, normalize
from lanqiao import lanqiao_lookup
from moe import LEVELS, city_query, resolve_scope

BASE = "https://cpcfinder.com"
ROUTES = {"player": "student", "school": "school", "contest": "contest"}
ID_FIELDS = {"student": "studentId", "school": "schoolId", "contest": "contestId"}
SEARCH_FIELDS = {"student": "name", "school": "school", "contest": "contest"}
COUNTS = ("championCount", "secCount", "thiCount", "goldCount", "silverCount", "bronzeCount")
PROFILE_FIELDS = {
    "student": ("name", "schoolName", "rating", "rank", *COUNTS),
    "school": ("name", "province", "rating", "rank", "maxRank", *COUNTS),
    "contest": ("name", "date", "place", "dataStatus", "note", "links", *COUNTS[-3:]),
}
AWARD_FIELDS = (
    "awardId", "contestId", "contestName", "cpcType", "date", "place", "teamId",
    "teamName", "schoolId", "schoolName", "medal", "medalType", "official", "rank",
    "officialRank", "schoolRank", "officialSchoolRank", "unofficialSchoolRank",
    "totalTeams", "totalOfficialTeams",
)
PAGE_SIZE = 50
MAX_PAGES = 8
MAX_PROFILES_TO_CHECK = 20


def source_url(kind, identifier):
    return f"{BASE}/{kind}/{identifier}"


def fields(row, keys):
    return {key: row[key] for key in keys if key in row}


def api_id(kind, value):
    if kind == "contest":
        if re.fullmatch(r"[0-9]{1,18}", str(value)) and int(value) > 0:
            return int(value)
        raise ValueError("比赛 ID 应为正整数")
    return str(UUID(str(value)))


def parse_identifier(kind, raw):
    value = urlsplit(raw)
    if value.scheme or value.netloc:
        parts = value.path.strip("/").split("/")
        if value.scheme != "https" or value.netloc != "cpcfinder.com" or len(parts) != 2 or parts[0] != kind:
            raise ValueError("请提供对应类型的 CPC Finder 公开页面链接或 ID")
        raw = parts[1]
    return api_id(kind, raw)


def identify_row(kind, row):
    try:
        return api_id(kind, row[ID_FIELDS[kind]])
    except (KeyError, ValueError, TypeError, AttributeError):
        raise SourceError("CPC Finder 返回了缺少有效 ID 的记录") from None


def cpc_data(get, path, expected):
    response = get(BASE + "/api/" + path)
    data = response.get("data") if isinstance(response, dict) else None
    if not isinstance(data, expected):
        raise SourceError("CPC Finder 的响应格式有变化")
    if expected is list and not all(isinstance(row, dict) for row in data):
        raise SourceError("CPC Finder 返回了格式异常的记录")
    return data


def search(get, kind, query, year=None):
    parameters = {SEARCH_FIELDS[kind]: query, "pageSize": PAGE_SIZE}
    if year is not None and kind == "contest":
        parameters.update({"from": f"{year}-01-01", "to": f"{year}-12-31"})
    source = f"{BASE}/{kind}?{urlencode({k: v for k, v in parameters.items() if k != 'pageSize'})}"
    rows = {}
    total = None
    warning = None
    for page in range(1, MAX_PAGES + 1):
        try:
            payload = get(f"{BASE}/api/{kind}?{urlencode(dict(parameters, current=page))}")
            data = payload["data"]
            meta = payload["pagination"]
            count, pages, size = (meta[k] for k in ("total", "pages", "pageSize"))
            if (
                not isinstance(data, list)
                or any(type(n) is not int for n in (count, pages, size))
                or count < 0 or size < 1 or pages != (count + size - 1) // size
                or meta["current"] != page or (total is not None and count != total)
                or len(data) != max(0, min(size, count - (page - 1) * size))
            ):
                raise SourceError("CPC Finder 分页信息不一致")
            for row in data:
                if not isinstance(row, dict) or not normalize(row.get("name")):
                    raise SourceError("CPC Finder 返回了缺少名称的记录")
                rows[identify_row(kind, row)] = row
            total = count
            if page >= pages:
                if len(rows) != total:
                    warning = "CPC Finder 分页存在重复或缺行"
                break
        except (KeyError, TypeError):
            warning = "CPC Finder 的搜索响应格式有变化"
            break
        except SourceError as err:
            warning = str(err)
            break
    else:
        warning = f"仅核查了前 {MAX_PAGES} 页，请补充更具体的线索"
    return list(rows.values()), {"source": source, "search_total": total, "search_warning": warning}


def candidate(kind, row):
    identifier = identify_row(kind, row)
    keys = {"student": ("name", "schoolName", "latestEventDate"),
            "school": ("name", "province"),
            "contest": ("name", "date", "place", "dataStatus")}
    return {"id": identifier, "url": source_url(kind, identifier), **fields(row, keys[kind])}


def show_candidates(result, candidates, limit):
    result.update(candidates=candidates[:limit], candidate_count=len(candidates))


def same(value, clue):
    return bool(clue) and normalize(value) == normalize(clue)


def in_city(school, school_names):
    return school_names is None or normalize(school) in school_names


def matches_event(row, args):
    return (
        (not args.year or str(row.get("date", "")).startswith(f"{args.year}-"))
        and (not args.team or same(row.get("teamName"), args.team))
        and (not args.contest or same(row.get("contestName"), args.contest))
        and (not args.contest_id or str(row.get("contestId")) == str(args.contest_id))
    )


def team_key(row):
    if row.get("contestId") and row.get("teamId"):
        return str(row["contestId"]), str(row["teamId"])
    return None


def school_teams(get, school):
    rows, coverage = search(get, "school", school)
    if coverage["search_warning"]:
        raise SourceError(coverage["search_warning"])
    return {
        team_key(award)
        for row in rows if same(row.get("name"), school)
        for award in cpc_data(get, f"school/{identify_row('school', row)}/awards", list)
        if team_key(award)
    }


def check_players(get, args, exact, result):
    event_clue = any((args.year, args.contest, args.contest_id, args.team))
    school_keys = None
    school_error = None
    confirmed = []
    limited = len(exact) > MAX_PROFILES_TO_CHECK
    for index, row in enumerate(exact):
        item = candidate("student", row)
        item["evidence"] = []
        profile_school = same(row.get("schoolName"), args.school)

        if not args.school and not event_clue:
            item["check"] = "name_only"
        elif args.school and not event_clue and profile_school:
            item.update(check="matches_clues", evidence=[{"schoolName": row["schoolName"], "via": "profile"}])
        elif index >= MAX_PROFILES_TO_CHECK:
            item["check"] = "unchecked"
        else:
            try:
                awards = cpc_data(get, f"student/{item['id']}/awards", list)
                matching = [award for award in awards if matches_event(award, args)]
                if args.school and matching:
                    if school_error:
                        raise school_error
                    if school_keys is None:
                        try:
                            school_keys = school_teams(get, args.school)
                        except SourceError as err:
                            school_error = err
                            raise
                    matching = [award for award in matching if team_key(award) in school_keys]
                item["evidence"] = [
                    fields(award, ("contestId", "contestName", "date", "teamName"))
                    for award in matching[:3]
                ]
                if args.school:
                    for evidence in item["evidence"]:
                        evidence.update(schoolName=args.school, via="school_awards")
                item["check"] = "matches_clues" if matching else "clues_not_found"
            except SourceError as err:
                item.update(check="unchecked", warning=str(err))
        if item["check"] == "matches_clues":
            confirmed.append(item["id"])
        result.append(item)

    rank = {"matches_clues": 0, "name_only": 1, "unchecked": 1, "clues_not_found": 2}
    result.sort(key=lambda row: rank[row["check"]])
    incomplete = any(row["check"] == "unchecked" for row in result)
    if limited and incomplete:
        return confirmed, "同名档案较多，部分档案尚未核对"
    return confirmed, "有档案的参赛线索未能核对" if incomplete else None


def resolve(get, args, kind, school_names=None):
    if args.id is not None:
        return args.id, {"source": source_url(kind, args.id), "basis": "supplied_id"}

    rows, result = search(get, kind, args.query, args.year)
    if school_names is not None and kind in ("student", "school"):
        field = {"student": "schoolName", "school": "name"}[kind]
        rows = [row for row in rows if in_city(row.get(field), school_names)]
        result["in_scope_search_count"] = len(rows)
    exact = [row for row in rows if same(row.get("name"), args.query)]
    candidates = []

    if kind == "student" and exact:
        matches, warning = check_players(get, args, exact, candidates)
        result["clue_warning"] = warning
        strong_clue = any((args.school, args.contest, args.contest_id, args.team))
        if len(matches) == 1 and strong_clue and not warning and not result["search_warning"]:
            return matches[0], {**result, "basis": "name_and_clues", "evidence": candidates[0]["evidence"]}
        reason = "insufficient" if matches or not strong_clue else "no_matching_clues"
    else:
        candidates = [candidate(kind, row) for row in (exact or rows)]
        # The contest search is a keyword search. A year can identify a single edition.
        if kind != "student" and not result["search_warning"]:
            if len(exact) == 1 or (kind == "contest" and args.year and len(rows) == 1):
                return candidates[0]["id"], {**result, "basis": "unique_search_match"}
        reason = "insufficient" if candidates else "not_found"
        if kind == "student" and candidates:
            reason = "no_exact_name"

    show_candidates(result, candidates, args.limit)
    if result["search_warning"] and result["search_total"] is None:
        result["status"] = "unavailable"
    elif result["search_warning"] or result.get("clue_warning"):
        result["status"] = "incomplete"
    else:
        result["status"] = reason
    return None, result


def record_fits(row, args, kind):
    if kind != "contest" and not matches_event(row, args):
        return False
    if kind == "contest" and (
        (args.school and not same(row.get("schoolName"), args.school))
        or (args.team and not same(row.get("teamName"), args.team))
    ):
        return False
    if args.medal and row.get("medalType") != args.medal:
        return False
    return not args.entry or row.get("official") is (args.entry == "official")


def award_view(row):
    entry = fields(row, AWARD_FIELDS)
    if row.get("contestId"):
        entry["contest_url"] = source_url("contest", row["contestId"])
    if isinstance(row.get("members"), list):
        entry["members"] = []
        for member in row["members"]:
            if not isinstance(member, dict) or not member.get("name"):
                continue
            person = fields(member, ("studentId", "name"))
            if person.get("studentId"):
                person["url"] = source_url("student", person["studentId"])
            entry["members"].append(person)
    return entry


def lookup_cpc(get, args, school_names=None):
    kind = ROUTES[args.mode]
    identifier, result = resolve(get, args, kind, school_names)
    if identifier is None:
        return result

    path = f"{kind}/{identifier}"
    result["source"] = source_url(kind, identifier)
    try:
        profile = cpc_data(get, path, dict)
        if identify_row(kind, profile) != identifier or not normalize(profile.get("name")):
            raise SourceError("CPC Finder 返回的档案与请求不一致")
        if kind == "student" and args.query and not same(profile.get("name"), args.query):
            raise SourceError("CPC Finder 档案姓名在查询期间发生变化")
    except SourceError as err:
        result.update(status="not_found" if err.status == 404 and args.id else "unavailable", error=str(err))
        return result

    if kind in ("student", "school"):
        school = profile.get({"student": "schoolName", "school": "name"}[kind])
        if not in_city(school, school_names):
            result.update(status="not_found", reason="档案所列学校未匹配到本次教育部名录范围")
            return result

    result.update(status="confirmed", id=identifier, profile=fields(profile, PROFILE_FIELDS[kind]))
    try:
        records = cpc_data(get, path + "/awards", list)
    except SourceError as err:
        result["records_error"] = str(err)
        return result

    filtered = [
        row for row in records if record_fits(row, args, kind)
        and (kind != "contest" or in_city(row.get("schoolName"), school_names))
    ]
    if kind != "contest":
        filtered.sort(key=lambda row: str(row.get("date") or ""), reverse=True)
    result.update(
        records_total=len(filtered), records_offset=args.offset,
        records=[award_view(row) for row in filtered[args.offset:args.offset + args.limit]],
        record_medals=dict(Counter(row["medalType"] for row in filtered if row.get("medalType"))),
    )
    return result


def query_text(value):
    stripped = value.strip()
    if not normalize(stripped) or len(stripped) > 120:
        raise argparse.ArgumentTypeError("请输入 1–120 个有效字符")
    return stripped


def bounded(low, high):
    def parse(value):
        number = int(value)
        if not low <= number <= high:
            raise argparse.ArgumentTypeError(f"取值范围为 {low}–{high}")
        return number
    return parse


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--timeout", type=bounded(1, 60), default=15, help="单次请求超时秒数")
    parser.add_argument("--cache-dir", help="将已完成查询写入此目录，供网络失败时参考")
    commands = parser.add_subparsers(dest="mode", required=True)
    for mode in ROUTES:
        command = commands.add_parser(mode)
        command.add_argument("query", nargs="?", type=query_text, help="选手姓名、学校名称或比赛关键词")
        command.add_argument("--id", help="CPC Finder ID 或公开页面链接")
        command.add_argument("--city", type=query_text, help="按教育部名录中的城市限定学校范围")
        command.add_argument("--level", choices=LEVELS, help="城市范围的办学层次，默认本科")
        command.add_argument("--limit", type=bounded(1, 500), default=20)
        command.add_argument("--offset", type=bounded(0, 100000), default=0, help="已定位记录的分页偏移")
        command.add_argument("--medal", choices=("GOLD", "SILVER", "BRONZE", "NONE"))
        command.add_argument("--entry", choices=("official", "star"))
        command.set_defaults(year=None, school=None, team=None, contest=None, contest_id=None)
        if mode == "player":
            contest = command.add_mutually_exclusive_group()
            contest.add_argument("--contest", type=query_text, help="参赛记录中的完整比赛名称")
            contest.add_argument("--contest-id", type=bounded(1, 10**18 - 1))
        if mode != "school":
            command.add_argument("--school", type=query_text, help="学校全称")
            command.add_argument("--team", type=query_text, help="队伍全名")
        command.add_argument("--year", type=bounded(1900, 2199), help="公历年份")
    args = parser.parse_args()
    if args.mode == "school" and args.query and not args.city and args.id is None:
        scope = city_query(args.query)
        if scope:
            args.city, level = scope
            args.level = args.level or level
            args.query = None
    city_list = args.mode == "school" and args.city and args.query is None and args.id is None
    if not city_list and (args.query is None) == (args.id is None):
        parser.error("请提供查询词或 --id 之一。查询城市院校时可以只提供 --city")
    if args.level and not args.city:
        parser.error("--level 需要与城市范围一起使用")
    if city_list and any((args.year, args.medal, args.entry)):
        parser.error("城市名录查询按当前官方名单筛选。按赛绩筛选时请另指定学校或比赛")
    if args.id is not None:
        if args.mode == "contest" and args.year is not None:
            parser.error("按比赛 ID 查询时无需再指定 --year")
        if args.mode == "player" and args.school:
            parser.error("按选手 ID 查询时无需提供用于区分同名选手的 --school")
        try:
            args.id = parse_identifier(ROUTES[args.mode], args.id)
        except ValueError as err:
            parser.error(str(err))
    return args


def run_lookup(data, args):
    result = {}
    school_names = None
    if args.city:
        scope = resolve_scope(data.read, args.city, args.level or "本科")
        result["school_scope"] = scope
        if scope["status"] != "resolved" or (args.query is None and args.id is None):
            return result
        school_names = {normalize(row["name"]) for row in scope["institutions"]}
        if args.school and not in_city(args.school, school_names):
            result["cpcfinder"] = {
                "status": "not_found",
                "reason": "指定学校未匹配到本次教育部名录范围，请核对学校全称、城市和办学层次。",
            }
            return result

    cpc = lookup_cpc(data.get, args, school_names)
    result["cpcfinder"] = cpc
    if args.query and args.mode in ("player", "school") and cpc["status"] != "confirmed":
        result["lanqiao"] = lanqiao_lookup(data.get, args.mode, args.query, args.school, args.limit, school_names)
    return result


def main():
    args = parse_args()
    data = PublicData(args.timeout, args.cache_dir)
    result = run_lookup(data, args)
    data.finalize(args, result)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 2 if any(result.get(key, {}).get("status") == "unavailable"
                    for key in ("school_scope", "cpcfinder")) else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
