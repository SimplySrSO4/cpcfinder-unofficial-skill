# CPC Finder 非官方查询技能

这是一个按 [Agent Skills 规范](https://agentskills.io/specification) 打包的竞赛查询技能。它通过 [CPC Finder](https://cpcfinder.com/) 查询 ICPC、CCPC 选手成绩、学校获奖统计和比赛榜单。查不到目标选手或学校时，技能会从 [蓝桥杯 Finder](https://lqbfinder.site/?mode=school) 查找补充线索。

## 安装

在拥有仓库访问权限的环境里，可以用 [skills CLI](https://github.com/vercel-labs/skills) 安装，并按提示选择要使用的客户端。

~~~sh
npx skills add SimplySrSO4/cpcfinder-unofficial-skill --skill cpcfinder-unofficial-skill
~~~

手动安装时，把 `cpcfinder-unofficial-skill` 目录复制到客户端的技能目录。请保留 [SKILL.md](SKILL.md)、`scripts/` 和 `references/` 的相对位置。

## 使用

安装后可以直接问「查一下某位选手在 2025 年的 ICPC 或 CCPC 成绩。我知道他的姓名和学校。」也可以用 Python 3.8 或更新版本直接运行脚本。脚本联网查询，使用 Python 标准库。

~~~sh
python3 scripts/cpcfinder.py player "选手姓名" --school "学校全称"
python3 scripts/cpcfinder.py contest "杭州" --year 2024 --medal GOLD
~~~

Windows 可以把 `python3` 换成 `py -3` 或 `python`。只能浏览网页的客户端可按[网页查证指南](references/web-lookup.md)查询。

如果只有姓名，技能会列出已找到的同名候选和用于区分的线索。确认档案后，技能会附上所依据的学校、赛事或队伍记录。工作流参考 [OIerDb 非官方查询技能](https://github.com/Mr-Python-in-China/oierdb-unofficial-skill)。
