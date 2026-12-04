# 用网页查证竞赛记录

此流程适用于有浏览器或网页读取工具的客户端。身份判定和结果表述遵循主技能中的规则。

## CPC Finder

下列入口可直接在浏览器里打开。使用 URL 参数时，先对输入值做百分号编码。

| 查询对象 | 网页 | 可选参数 |
| --- | --- | --- |
| 选手 | [选手列表](https://cpcfinder.com/student) | `name` 姓名，`school` 学校 |
| 学校 | [学校列表](https://cpcfinder.com/school) | `school` 学校 |
| 比赛 | [比赛列表](https://cpcfinder.com/contest) | `contest` 比赛关键词，`from` 和 `to` 起止日期（YYYY-MM-DD） |

1. 先按姓名查看各页的精确姓名候选。涉及历史学校时，保留姓名查询的结果再逐条核对。核查同名和历史学校时，打开选手详情页和比赛的队伍名单，核对同场比赛的队名、学校与队员。如果只能确认部分候选或页面，注明已核查范围。
2. 同一档案以详情页 URL 中的 ID 标识。学校和比赛也有详情页。引用奖牌、队伍、排名时附详情页或榜单链接，并保留比赛页面上的排名口径和数据缺失标记。

如果网页读取工具无法运行 JavaScript，可试读 CPC Finder 网页使用的公开 JSON。给上表的路径加 `/api` 前缀，列表带 `current=1&pageSize=50` 后按 `pagination.pages` 翻页。例如 [按年份查杭州站](https://cpcfinder.com/api/contest?contest=%E6%9D%AD%E5%B7%9E&from=2024-01-01&to=2024-12-31&current=1&pageSize=50)。用返回的 ID 读取 `/api/student/{id}`、`/api/school/{id}` 或 `/api/contest/{id}`，路径末尾加 `/awards` 获取竞赛记录。回答时优先引用对应网页。

如需核对历史学校，比较选手记录和学校记录的 `contestId` 与 `teamId`，两者同时一致才引用该场比赛作为学校证据。只有比赛 ID 一致时，继续核对该队的名单。读取出错或翻页中断时标明查询不完整。

## 蓝桥杯 Finder

当 CPC Finder 无法定位选手或学校时，使用蓝桥杯 Finder 查找补充线索。

- 打开[选手搜索](https://lqbfinder.site/?mode=person&editions=all)，输入姓名及已知学校，核对届数选择为全部。页面链接可用 `q`、`school` 和 `editions=all` 预填。
- 打开[学校搜索](https://lqbfinder.site/?mode=school)，输入学校名称。页面链接可用 `q` 预填。
- 查看候选的学校、届数、赛段、科目及奖项。引用搜索页或选手详情链接，并将跨站的同名同校记录描述为待核对的线索。让用户知道哪个学校或哪场比赛可以用来进一步确认。
- 蓝桥杯页面需要运行 JavaScript。若工具只读到了网页壳或加载状态，标明蓝桥杯结果尚未核查，并给出预填搜索链接。
