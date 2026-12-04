---
name: cpcfinder-unofficial-skill
description: 查询 CPC Finder 上的 ICPC、CCPC 选手档案、参赛成绩、学校获奖统计、比赛榜单和队伍成员。按教育部名录将模糊搜索限定到指定城市的院校。用学校、队名、赛事或档案链接区分同名选手。CPC Finder 无法定位时，查询蓝桥杯 Finder 补充线索并列出未确认的候选。 Use for public XCPC results, contest standings, and contestant disambiguation.
---

# XCPC 公开成绩查询

以 [CPC Finder](https://cpcfinder.com/) 为主。选手或学校查询无法定位到目标档案时，脚本会查询 [蓝桥杯 Finder](https://lqbfinder.site/?mode=school)。蓝桥杯 Finder 收录软件类个人赛获奖记录，可提供姓名、学校、参赛届数、赛段和科目等线索。两站暂无可用于自动关联档案的共同标识。工作流参考 [OIerDb 非官方查询技能](https://github.com/Mr-Python-in-China/oierdb-unofficial-skill)。

## 查询方式

- 能运行命令并联网时，用技能目录里的 [查询脚本](scripts/cpcfinder.py)。它需要 Python 3.8 或更新版本。城市筛选读取教育部的 Excel 附件，需要在运行脚本的 Python 环境中安装 [requirements-city.txt](requirements-city.txt)。先进入 `SKILL.md` 所在目录，或在命令中给出带引号的脚本路径。Windows 可用 `py -3` 或 `python`。
- 无法运行脚本时，按[网页查证指南](references/web-lookup.md)查询公开页面和接口。在脚本报告来源访问失败或查询不完整时，也可以通过网页核对。
- 当前客户端无法访问网站时，把相关搜索页链接交给用户，并标明哪些结果尚未核查。

~~~bash
python3 scripts/cpcfinder.py player '选手姓名'
python3 scripts/cpcfinder.py player '选手姓名' --school '学校全称' --year 2026
python3 scripts/cpcfinder.py player '选手姓名' --contest-id 57 --team '队伍全名'
python3 scripts/cpcfinder.py player --id 'CPC Finder 选手档案链接或 ID'
python3 scripts/cpcfinder.py school '学校全称' --year 2025
python3 scripts/cpcfinder.py school '杭州的大学'
python3 scripts/cpcfinder.py school --city '杭州市' --level 专科
python3 scripts/cpcfinder.py player '选手姓名' --city '杭州'
python3 scripts/cpcfinder.py contest --id 57 --city '杭州'
python3 scripts/cpcfinder.py contest '杭州' --year 2024 --entry official --medal GOLD
python3 scripts/cpcfinder.py contest --id 57 --school '学校全称' --team '队伍全名'
~~~

- `--year` 指公历年。用 `--contest` 指定完整比赛名称，或先查比赛再用 `--contest-id`。选手查询中的 `--school` 用于身份核对，返回的档案可含其他学校的参赛经历。
- `--entry official` 筛正式队伍，`--entry star` 筛打星队伍。`--medal` 可选 `GOLD`、`SILVER`、`BRONZE`、`NONE`。这些条件筛选已定位的记录，不能用来决定同名者是谁。
- 默认显示最多 20 条。用 `--limit` 控制条数，用 `--offset` 翻看已定位档案或榜单的明细。输出里的总数可用于标注截断。搜索页或资料分片未查全时，先向用户交代缺口。
- 每次先查实时来源。若需要留存快照，可在子命令前传 `--cache-dir 路径`。查不到实时数据或查询不完整时，`previous_snapshot` 是相同查询的旧结果，引用时标明采集时间。

## 城市范围的模糊搜索

- 用户给出城市时，以教育部《全国普通高等学校名单》的“所在地”和“办学层次”框定院校。把自然语言里的城市传给 `--city`，例如“杭州的大学”可用 `school --city 杭州`。默认查本科，用户指定专科或全部时传 `--level 专科` 或 `--level 全部`。名录中的本科院校也包括标为本科的职业技术大学等院校。
- 用户只给省份或自治区时，说明范围过于模糊，请补充具体城市。北京、天津、上海、重庆按城市查询。“吉林”有省市歧义时，请用“吉林市”确认。收到不同于所在地字段的校区地址时，单独核对校区，保留名录对学校本身的分类。
- `school --city` 返回该轮筛选的完整院校名单。附公告链接和 `as_of` 日期。再查选手、比赛队伍或某所学校时，用相同的 `--city` 和 `--level` 限定学校。按档案所列学校或榜单队伍所属学校与名录全称核对，简称或曾用名需要另外验证。比赛的 `--city` 指学校所在地，赛站仍用比赛关键词或 ID 定位。
- 城市范围可以缩小同名候选名单。确认个人时仍需表明可以区分其档案的证据。如名录获取失败，说明城市范围未核查，保留用户给出的范围。

## 判断能否定位到个人

1. 档案链接或 ID 由用户提供，且网站返回对应档案时，可以引用该档案。按姓名查询时，需要精确姓名和能区分档案的补充线索。只有一个同名命中、仅有年份、拼音相似、评分靠前，都不足以定位。
2. 学校线索可与档案所列学校核对。核对历史学校或同时指定学校、年份、赛事、队名时，要在同一条参赛记录里核实这些线索。脚本用比赛与队伍 ID 对照学校的参赛记录。
3. `confirmed` 表示已定位到 CPC Finder 档案。引用支撑判断的线索，附档案或榜单链接。`insufficient`、`no_exact_name`、`no_matching_clues` 分别表示无法唯一定位、没有精确姓名命中、所查档案未见所给线索。明确说「目前不能确认到个人」，列出最相关的候选、各自学校、能核对的参赛线索和链接。指出还需要哪项信息，例如学校全称、比赛站点和年份、队名或档案链接。
4. 核查蓝桥杯 Finder 的 `leads`，把姓名、学校和获奖届数作为下一步核对线索。两站同名同校可以提高候选的相关性，仍需用户或具体参赛记录佐证才能把它们归为同一人。保留蓝桥杯记录的赛项和来源链接。CPC 赛事和公历年份条件不会自动套到蓝桥杯届数上。查询范围过宽时，优先用用户已给的学校全称缩小范围，或从脚本的搜索链接核对页面。

## 解释成绩和数据缺口

- 以详情页中的 `rank` 为 CPC Finder 档案排名。比赛的 `rank` 是全部队伍排名，`officialRank` 是正式队伍排名。结合 `official` 报告正式或打星身份。比赛榜单的奖项按队伍计数，队员来自该队公开名单。
- `profile` 中的奖牌数和评分是档案资料。筛选后的记录和奖牌数用 `records_total`、`record_medals`。把学校按队伍统计的奖牌数与选手人数区分开。
- `not_found` 只表示此次查询未命中。遇到 `incomplete`、`unavailable`、`records_error`，或比赛 `dataStatus` 显示榜单缺失时，按来源说明哪些信息查到了、哪些无法核查。蓝桥杯 Finder 可辅助查询选手和学校，XCPC 比赛榜单仍以 CPC Finder 的覆盖为准。
