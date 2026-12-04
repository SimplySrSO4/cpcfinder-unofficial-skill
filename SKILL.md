---
name: cpcfinder-unofficial-skill
description: 查询 CPC Finder 上的 ICPC、CCPC 选手档案、参赛成绩、学校获奖统计、比赛榜单和队伍成员。用学校、队名、赛事或档案链接区分同名选手。CPC Finder 无法定位时，查询蓝桥杯 Finder 补充线索并列出未确认的候选。 Use for public XCPC results, contest standings, and contestant disambiguation.
---

# XCPC 公开成绩查询

以 [CPC Finder](https://cpcfinder.com/) 为主。选手或学校查询无法定位到目标档案时，脚本会查询 [蓝桥杯 Finder](https://lqbfinder.site/?mode=school)。蓝桥杯 Finder 收录软件类个人赛获奖记录，可提供姓名、学校、参赛届数、赛段和科目等线索。两站暂无可用于自动关联档案的共同标识。工作流参考 [OIerDb 非官方查询技能](https://github.com/Mr-Python-in-China/oierdb-unofficial-skill)。

## 查询方式

- 能运行命令并联网时，用技能目录里的 [查询脚本](scripts/cpcfinder.py)。它使用 Python 3.8 及以上的标准库。先进入 `SKILL.md` 所在目录，或在命令中给出带引号的脚本路径。Windows 可用 `py -3` 或 `python`。
- 无法运行脚本时，按[网页查证指南](references/web-lookup.md)查询公开页面和接口。在脚本报告来源访问失败或查询不完整时，也可以通过网页核对。
- 当前客户端无法访问网站时，把相关搜索页链接交给用户，并标明哪些结果尚未核查。

~~~bash
python3 scripts/cpcfinder.py player '选手姓名'
python3 scripts/cpcfinder.py player '选手姓名' --school '学校全称' --year 2026
python3 scripts/cpcfinder.py player '选手姓名' --contest-id 57 --team '队伍全名'
python3 scripts/cpcfinder.py player --id 'CPC Finder 选手档案链接或 ID'
python3 scripts/cpcfinder.py school '学校全称' --year 2025
python3 scripts/cpcfinder.py contest '杭州' --year 2024 --entry official --medal GOLD
python3 scripts/cpcfinder.py contest --id 57 --school '学校全称' --team '队伍全名'
~~~

- `--year` 指公历年。用 `--contest` 指定完整比赛名称，或先查比赛再用 `--contest-id`。选手查询中的 `--school` 用于身份核对，返回的档案可含其他学校的参赛经历。
- `--entry official` 筛正式队伍，`--entry star` 筛打星队伍。`--medal` 可选 `GOLD`、`SILVER`、`BRONZE`、`NONE`。这些条件筛选已定位的记录，不能用来决定同名者是谁。
- 默认显示最多 20 条。用 `--limit` 控制条数，用 `--offset` 翻看已定位档案或榜单的明细。输出里的总数可用于标注截断。搜索页或资料分片未查全时，先向用户交代缺口。
- 每次先查实时来源。若需要留存快照，可在子命令前传 `--cache-dir 路径`。查不到实时数据或查询不完整时，`previous_snapshot` 是相同查询的旧结果，引用时标明采集时间。

## 判断能否定位到个人

1. 档案链接或 ID 由用户提供，且网站返回对应档案时，可以引用该档案。按姓名查询时，需要精确姓名和能区分档案的补充线索。只有一个同名命中、仅有年份、拼音相似、评分靠前，都不足以定位。
2. 学校线索可与档案所列学校核对。核对历史学校或同时指定学校、年份、赛事、队名时，要在同一条参赛记录里核实这些线索。脚本用比赛与队伍 ID 对照学校的参赛记录。
3. `confirmed` 表示已定位到 CPC Finder 档案。引用支撑判断的线索，附档案或榜单链接。`insufficient`、`no_exact_name`、`no_matching_clues` 分别表示无法唯一定位、没有精确姓名命中、所查档案未见所给线索。明确说「目前不能确认到个人」，列出最相关的候选、各自学校、能核对的参赛线索和链接。指出还需要哪项信息，例如学校全称、比赛站点和年份、队名或档案链接。
4. 核查蓝桥杯 Finder 的 `leads`，把姓名、学校和获奖届数作为下一步核对线索。两站同名同校可以提高候选的相关性，仍需用户或具体参赛记录佐证才能把它们归为同一人。保留蓝桥杯记录的赛项和来源链接。CPC 赛事和公历年份条件不会自动套到蓝桥杯届数上。查询范围过宽时，优先用用户已给的学校全称缩小范围，或从脚本的搜索链接核对页面。

## 解释成绩和数据缺口

- 以详情页中的 `rank` 为 CPC Finder 档案排名。比赛的 `rank` 是全部队伍排名，`officialRank` 是正式队伍排名。结合 `official` 报告正式或打星身份。比赛榜单的奖项按队伍计数，队员来自该队公开名单。
- `profile` 中的奖牌数和评分是档案资料。筛选后的记录和奖牌数用 `records_total`、`record_medals`。把学校按队伍统计的奖牌数与选手人数区分开。
- `not_found` 只表示此次查询未命中。遇到 `incomplete`、`unavailable`、`records_error`，或比赛 `dataStatus` 显示榜单缺失时，按来源说明哪些信息查到了、哪些无法核查。蓝桥杯 Finder 可辅助查询选手和学校，XCPC 比赛榜单仍以 CPC Finder 的覆盖为准。
