# SPDX-License-Identifier: MIT
"""Read the public static search index used by lqbfinder.site."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import re
from urllib.parse import quote, urlencode

from finder_http import SourceError, normalize

BASE = "https://lqbfinder.site"
MAX_PERSON_SHARDS = 16
MAX_DETAIL_SHARDS = 8
AWARDS = {0: "特等奖", 1: "一等奖", 2: "二等奖", 3: "三等奖"}
STAGES = {1: "省赛", 2: "国赛"}


def load(get, path):
    return get(f"{BASE}/data/{path}.json")


def lqb_text(value):
    return "".join(normalize(value).split())


def token_rows(get, kind, token, shard_count):
    key = f"{kind}:{token}"
    hashed = 2166136261
    # The site hashes JavaScript UTF-16 code units, including both units of a surrogate pair.
    utf16 = key.encode("utf-16-le")
    for i in range(0, len(utf16), 2):
        unit = int.from_bytes(utf16[i:i + 2], "little")
        hashed = ((hashed ^ unit) * 16777619) & 0xFFFFFFFF
    shard = load(get, f"search/{hashed % shard_count:02x}")
    if isinstance(shard, dict):
        return set(shard.get(key, []))
    for indexed_key, deltas in shard:
        if indexed_key == key:
            row = 0
            rows = set()
            for delta in deltas:
                row += delta
                rows.add(row)
            return rows
    return set()


def name_rows(get, name, shard_count):
    if re.fullmatch(r"[0-9a-z]{1,24}", name):
        return token_rows(get, "p", name, shard_count), True
    if len(name) == 1:
        return token_rows(get, "c", name, shard_count), False
    grams = dict.fromkeys(name[i:i + 2] for i in range(len(name) - 1))
    rows = None
    for gram in grams:
        matches = token_rows(get, "n", gram, shard_count)
        rows = matches if rows is None else rows & matches
        if not rows:
            break
    return rows or set(), False


def shard_rows(get, key, directory, groups, cap, row_id):
    items = {}
    warnings = []
    if len(groups) > cap:
        warnings.append(f"仅核查 {cap}/{len(groups)} 个{key}分片")
    shards = sorted(groups)[:cap]

    def request(shard):
        try:
            bucket = {row[row_id]: row for row in load(get, f"{directory}/{shard}")}
            selected = {index: bucket[index] for index in groups[shard]}
            return selected, None
        except (SourceError, KeyError, TypeError, IndexError) as err:
            return {}, f"{key}分片 {shard} 无法读取或缺少记录（{err}）"

    with ThreadPoolExecutor(max_workers=4) as pool:
        for rows, error in pool.map(request, shards):
            items.update(rows)
            if error:
                warnings.append(error)
    return items, warnings


def group_shards(ids, size):
    groups = defaultdict(set)
    for identifier in ids:
        groups[(identifier - 1) // size].add(identifier)
    return groups


def player_leads(get, manifest, query, school, limit, school_scope):
    rows, phonetic = name_rows(get, lqb_text(query), manifest["tokenShards"])
    if not rows:
        return [], 0, []
    dictionary = load(get, "dict")
    schools = {row[0]: row[1] for row in dictionary["schools"]}
    if school:
        matching_ids = [i for i, name in schools.items() if lqb_text(name) == lqb_text(school)]
        school_rows = set()
        for identifier in matching_ids:
            school_rows.update(load(get, f"schools/{identifier}"))
        rows &= school_rows
    groups = group_shards(rows, manifest["personShardSize"])
    people, warnings = shard_rows(get, "选手", "people", groups, MAX_PERSON_SHARDS, 0)
    candidates = [
        row for _, row in sorted(people.items())
        if (lqb_text(row[3]) == lqb_text(query) or phonetic)
        and (school_scope is None or normalize(schools.get(row[4])) in school_scope)
    ]
    if school:
        school_matches = [
            row for row in candidates if lqb_text(schools.get(row[4])) == lqb_text(school)
        ]
        if len(school_matches) != len(candidates):
            warnings.append("蓝桥杯 Finder 的学校索引与部分选手记录不一致")
        candidates = school_matches
    exact = [row for row in candidates if lqb_text(row[3]) == lqb_text(query)]
    approximate = [row for row in candidates if lqb_text(row[3]) != lqb_text(query)]
    candidates = exact + approximate

    shown = candidates[:limit]
    details, detail_warnings = shard_rows(
        get, "获奖", "details", group_shards((row[1] for row in shown), manifest["detailShardSize"]),
        MAX_DETAIL_SHARDS, 0,
    )
    warnings.extend(detail_warnings)
    subjects = {row[0]: row[4] for row in dictionary["subjects"]}
    provinces = {row[0]: row[1] for row in dictionary["provinces"]}
    regions = {row[0]: row[1] for row in dictionary["regions"]}
    leads = []
    for row in shown:
        school_name = schools.get(row[4])
        params = {"mode": "person", "q": row[3], "editions": "all"}
        if school_name:
            params["school"] = school_name
        entry = {
            "name": row[3], "school": school_name,
            "name_match": "exact" if lqb_text(row[3]) == lqb_text(query) else "approximate",
            "url": f"{BASE}/?{urlencode(params)}",
            "profile_url": f"{BASE}/contestants/{quote(row[2], safe='')}",
        }
        if row[1] in details:
            awards = details[row[1]][1]
            entry["award_count"] = len(awards)
            entry["recent_awards"] = [
                {
                    "edition": award[0], "stage": STAGES.get(award[1]),
                    "region": regions.get(award[2]) or provinces.get(award[3]),
                    "subject": subjects.get(award[5]),
                    "award": AWARDS.get(award[6]),
                }
                for award in sorted(awards, key=lambda award: (award[0], award[1]), reverse=True)[:3]
            ]
        leads.append(entry)
    return leads, len(candidates), warnings


def school_leads(get, query, limit, school_scope):
    rows = load(get, "schools/index")
    candidates = [row for row in rows if lqb_text(query) in lqb_text(row[1])
                  and (school_scope is None or normalize(row[1]) in school_scope)]
    candidates.sort(key=lambda row: lqb_text(row[1]) != lqb_text(query))
    keys = ("nationalFirst", "nationalSecond", "nationalThird", "provincialFirst", "provincialSecond", "provincialThird")
    leads = [
        {
            "school": row[1], "url": f"{BASE}/?{urlencode({'mode': 'school', 'q': row[1]})}",
            "profile_url": f"{BASE}/schools/{quote(row[1], safe='')}",
            "awards": dict(zip(keys, row[3:9])),
        }
        for row in candidates[:limit]
    ]
    return leads, len(candidates), []


def lanqiao_lookup(get, mode, query, school, limit, school_scope=None):
    params = {"mode": "person" if mode == "player" else "school", "q": query}
    if mode == "player":
        params["editions"] = "all"
        if school:
            params["school"] = school
    result = {"source": f"{BASE}/?{urlencode(params)}", "use": "auxiliary_only"}
    try:
        manifest = load(get, "manifest")
        if manifest.get("schema") != "static_v2":
            raise SourceError("蓝桥杯 Finder 的静态索引格式有变化")
        result["data_generated_at"] = manifest.get("generatedAt")
        if mode == "player":
            leads, count, warnings = player_leads(get, manifest, query, school, limit, school_scope)
        else:
            leads, count, warnings = school_leads(get, query, limit, school_scope)
    except SourceError as err:
        result.update(status="unavailable", error=str(err))
    except (KeyError, TypeError, AttributeError, IndexError, ValueError, ArithmeticError):
        result.update(status="unavailable", error="蓝桥杯 Finder 返回的索引或记录格式有变化")
    else:
        status = "incomplete" if warnings else ("leads_found" if leads else "not_found")
        result.update(status=status, leads=leads, observed_lead_count=count, warnings=warnings)
    return result
