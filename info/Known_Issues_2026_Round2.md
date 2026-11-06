# 2026 冬奥会网站 — 第二轮规则表审查问题清单

> 生成日期：2026-11-05
> 依据：2026 Winter Olympics Rulebook（57 页）逐页复核 + 当前代码对照
> 编号：接续 `Known_Issues_2026.md` 的 1–38，本文件为 **39–60**
> 范围：只记录 **1–38 之外的新发现**；已排除、已解决、待确认的旧项不重复
> 状态：全部未关闭

## 概览

| 优先级 | 数量 | 含义                                      |
| ------ | ---- | ----------------------------------------- |
| P1     | 5    | 可能直接影响成绩、名次或资格              |
| P2     | 13   | 规则口径需确认，或缺少输入校验/数据完整性 |
| P3     | 4    | 实现、时区、清理与部署注意事项            |

---

## P1 — 可能直接影响成绩/名次/资格

### 39. 篮球“女子得分翻倍”没有提示或计算

- [ ] **问题**：项目只记录最终比分，页面没有“女子得分翻倍”的提示，也没有女子得分明细。

- **规则表**：p.24 `Female players' points scored within the game doubles.`
- **影响**：记分员若直接输入原始比分，女子得分不会翻倍，篮球比分和名次可能错误。
- **位置**：`frontend/management_general_round1/2/3.html`
- **建议**：至少在篮球比赛页加入提示；若要自动计算，需要记录女子得分。
  加入提示，输入计算后比分

### 40. 羽毛球 R3 同分时比较了错误的数据

- [ ] **问题**：R3 同分时，`_compute_general_standings` 的 `points_for` 累加的是 `score1/score2`，而羽毛球这两个字段存的是**赢下的局数**（0–2），不是每局的实际得分。

- **规则表**：p.39 先比赢的场数，相同再比 points（每局得分）。
- **影响**：两名选手场数相同时，排名可能与规则表不一致。
- **位置**：`backend/routes_management.py`（`_compute_general_standings`、羽毛球 `_process_badminton_match_submission`）
- **建议**：羽毛球 R3 的同分项改为累加 `set_scores` 中的实际得分。
  依照建议修改

### 41. 田径接力“+5 秒罚时”无法录入

- [ ] **问题**：`TrackFieldHeat/Final` 只有 minutes/seconds，没有罚时字段或页面入口。

- **规则表**：p.18 接力选手超出接力区（约 5–10 米），总时间 **+5 秒**。
- **影响**：只能人工在秒数里加 5 秒，容易漏，影响名次。
- **位置**：`backend/core.py`（TimedLaneResultMixin）、`frontend/management_track_field_*.html`
- **建议**：增加 penalty 字段/输入框，或在接力页明确提示“违规请自行 +5s”。
- 添加penalty输入框（同时考虑好移动端适配）

### 42. 躲避球技术犯规、起跑累积没有记录

- [ ] **问题**：`GeneralMatch` 只有 `left1/left2`（存活人数），没有 false start 次数或 technical foul 计数。

- **规则表**：p.35 false start 累积且跨局不重置；p.36 一局两次 technical foul 取消资格，technical foul 全程累积。
- **影响**：涉及取消资格/球权时只能线下记，系统无法提示。
- **位置**：`backend/core.py`（GeneralMatch）、`frontend/management_general_round*.html`
- **建议**：至少增加技术犯规计数；若时间紧，在页面写清“由裁判线下累计”。
  加入提示。添加取消资格的选项

### 43. ~~“混合宿舍可派全女生队”没有建模~~

- [ ] **问题**：比赛行只有 `house1_id/house2_id`，没有“本场是否为全女生队”的标记。

- **规则表**：p.9 混合宿舍对全女生宿舍时，可选择派全女生队；p.31（足球）与 p.48（飞盘）也有相关特殊规则。
- **影响**：足球小球门/进球翻倍/无门将、飞盘 3 名女生等规则无法在系统里体现。
- **位置**：`backend/core.py`（GeneralMatch/Football 系列）、足球/飞盘管理页
- **建议**：比赛行加 `all_girls_team` 标记，至少用于展示提示；或明确由裁判线下执行。
- 线下执行，不必修改

---

## P2 — 规则口径需确认，或缺少校验/数据完整性

### ~~44. 网球决赛 deuce/tiebreak 未建模~~

- [ ] **问题**：决赛把每一局当作一个 “set”，分值只允许 `0/15/30/40/Win`，先到 4 局获胜。

- **规则表**：p.42 “1 set of 4 games for Finals (with tiebreaks and deuces)”。
- **影响**：无法记录 deuce/Advantage、抢七细节；若 3–3 后按 tiebreak 处理，逻辑会不同。
- **位置**：`frontend/management_general_round3.html`、`backend/routes_management.py`
- **建议**：确认 CORE 实际是否“先到 4 局、3–3 抢七”；若是，补一局 tiebreak 的录入口径。
- 是抢7

### 45. 美食大赛每轮 12–1 分是项目假设

- [ ] **问题**：规则表只写“按每轮排名给分”，没有给具体分值；项目使用第 1 名 12 分、第 12 名 1 分。

- **规则表**：p.41。
- **影响**：如果 CORE 使用其他分值（例如 12/10/8…），最终排名会不同。
- **位置**：`backend/routes_sports.py`（`_round_points`）
- **建议**：确认分值表；若不同，只需改 `_round_points`。
  等确认

### ~~46. 皮划艇“2 名选手”如何合成宿舍成绩未定义~~

- [ ] **问题**：规则表每宿舍 2 名选手（1 男 1 女），项目 `KayakingResult` 是每宿舍一条时间，没有第二人成绩。

- **规则表**：p.50。
- **影响**：如果两人分别计时，系统无法合并；如果只取一人成绩，需要明确规则。
- **位置**：`backend/core.py`（KayakingResult）、`frontend/management_kayaking_results.html`
- **建议**：确认是“男女分开各算一个项目”还是“两人成绩相加/取最快”。
- ~~不用改，依照现有即可~~

### ~~47. 男女项目完整性、重复事件没有校验~~

- [ ] **问题**：系统有 `Event.gender`，但不检查是否同时建了 Male/Female 两个事件，也不阻止同名/同性别重复建事件。

- **规则表**：p.4 多数项目是“每宿舍 1 男 1 女”。
- **影响**：漏建一个性别会少一半成绩；重复建会重复发分。
- **位置**：`backend/routes_management.py`（create-event）、`frontend/management_events_list.html`
- **建议**：管理端加“该项目是否已建 Male/Female”检查，或至少在建事件时提示。
- 在重复时加提示

### ~~48. 比赛结束条件/上限未校验~~

- [ ] **问题**：项目只收整数比分，不校验比赛上限。

- **规则表**：篮球 p.24（10 分钟 / 15 分）、排球 p.27（21 分 / 15 分钟）、飞盘 p.48（9 分 / 15 分钟）。
- **影响**：可以录入不可能/超限的比分。
- **位置**：`backend/routes_management.py`（general round 1/2/3）
- **建议**：按 `general_type` 加简单上限校验，或在页面提示。
- 相信core team

### ~~49. 目标分/两分领先未校验~~

- [ ] **问题**：项目接受任意整数，不校验 11/15/21 分目标，也不校验“领先 2 分”。

- **规则表**：羽毛球 p.38（21/11/15，10/14/20 后需领先 2 分）、乒乓球 p.44（11 分且领先 2 分）、网球 p.42（11 分）。
- **影响**：11:10 这种未结束的比分可以被保存为最终比分。
- **位置**：`backend/routes_management.py`（general round 1/2/3）
- **建议**：至少对羽毛球/乒乓球/网球加目标分与两分领先校验。
- 相信core team

### ~~50. 射箭/飞镖上限未校验~~

- [ ] **问题**：资格赛录分数时只做 `int()`，没有范围检查。

- **规则表**：射箭 p.46–47（18 箭 × 2 人 = 36 箭，最高 360）；飞镖 p.52–54（8 轮 × 3 镖 = 24 镖）。
- **影响**：可能录入超过理论最高分的成绩。
- **位置**：`backend/routes_management.py`（archery/darts qualifying）
- **建议**：射箭校验 0–360；飞镖按 count-up 理论最大值校验。
- 相信core team

### 51. 跳远未按厘米取整

- [ ] **问题**：跳远距离接受任意浮点并直接显示，没有四舍五入到 cm。

- **规则表**：p.19 “Measurements are rounded to the nearest centimeter.”
- **影响**：可能出现 5.237 m 这样的成绩，与裁判记录不一致。
- **位置**：`backend/routes_management.py`（`management_track_field_long_jump`）
- **建议**：保存/显示时 `round(value)` 到整数 cm。
- 可以，round一下

### ~~52. 象棋 5+3 时间控制未记录~~

- [ ] **问题**：项目没有棋钟、时间控制或剩余时间字段。

- **规则表**：p.55 Blitz Chess，5 分钟 + 每步 3 秒。
- **影响**：超时判负只能线下处理，系统无法记录。
- **位置**：`backend/core.py`（ChessMatch/ChessBoard）
- **建议**：确认是否需要站内记录；若不需要，在页面注明“时间由裁判控制”。
- 不用改，不用加

### ~~53. 篮球加时“先到 3 分”未记录~~

- [ ] **问题**：`GeneralMatch` 只有最终比分，没有加时标记或加时比分。

- **规则表**：p.25 加时先到 3 分获胜。
- **影响**：加时结果只能合并进最终比分，无法区分。
- **位置**：`backend/core.py`（GeneralMatch）
- **建议**：低优先级；至少页面提示“加时先到 3 分”。
- 不用改

### ~~54. 田径固定 heat 分组未预置~~

- [ ] **问题**：预赛页是空白手选宿舍，没有按规则表预置 Heat 1/2/3。

- **规则表**：p.11 给出 Heat 1: A3, A6, B4, Faculty；Heat 2: A4, A5, B5, C3；Heat 3: B3, C4, C5, C6。
- **影响**：需要管理员手工照表填；填错会影响预赛对阵。由于今年没有 Faculty、改成 12 个宿舍，具体分组需 CORE 重新确认。
- **位置**：`backend/routes_management.py`（`_ensure_track_field_heats`）
- **建议**：确认今年 12 宿舍的固定分组后预置，或保留手选并在页面显示建议分组。
- 不用改

### 55. 足球 R2/R3 页面缺“女生进球翻倍”提示

- [ ] **问题**：R1 规则提示里有“female goals count double”，R2/R3 没有。

- **规则表**：p.32 该条适用于全场，未限定轮次。
- **影响**：R2/R3 记分员可能漏算。
- **位置**：`frontend/management_football_round2.html`、`round3.html`
- **建议**：在 R2/R3 规则提示中补一句。
- 补上

### ~~56. 比赛时长/节次未跟踪~~

- [ ] **问题**：系统只有 Event 的 start/end，没有每场比赛的时长、半场、休息或换线标记。

- **规则表**：足球 15 分钟 + 5 分钟休息（p.31）、排球 15 分钟（p.27）、飞盘决赛 20 分钟（p.48）、躲避球上下半场换线（p.34）。
- **影响**：只能线下计时；比分正确时不影响名次，但无法在系统里核对。
- **位置**：`backend/core.py`、足球/排球/飞盘/躲避球管理页
- **建议**：低优先级；至少在页面显示规则时长。
- 不用

---

## P3 — 实现、时区、清理与部署

### ~~57. 时区假设较硬~~

- [ ] **问题**：`datetime.now()` 使用服务器本地时间；首页倒计时固定拼 `+08:00`。

- **影响**：部署机不在 Asia/Shanghai 时，Day 6 锁定、release time、倒计时会偏。
- **位置**：`backend/core.py`、`backend/helpers.py`、`backend/routes_public.py`（`event_start_iso`）
- **建议**：统一使用 `Asia/Shanghai` 时区，或从配置读取时区。
- 不用改

### 58. `_add_house_points` 已变成 no-op，但仍被多处调用

- [ ] **问题**：P3-30 已去掉 `House.points` 存储，积分改为事件重算；但 `_add_house_points` 函数和 14 处调用仍保留。

- **影响**：行为正确，但代码有误导性，后续维护容易误以为还在写缓存。
- **位置**：`backend/routes_management.py`、`backend/routes_sports.py`
- **建议**：清理调用点，只保留 `manual_*_player_id` 的赋值。
- 清理调用点

### 59. `schema_mysql.sql` 的 CREATE 仍包含已删除的列/表

- [ ] **问题**：`houses.points`、`events.mixed_type`、`football_round1_matches.team1_houses/team2_houses`、`mixed_teams/mixed_finals` 仍在文件前半段的 `CREATE TABLE` 中，靠末尾 2026-11-05 段再 DROP。

- **影响**：按“末尾新增”的要求是对的，但新读者看 schema 会以为这些字段还在；只执行前半段会残留。
- **位置**：`database/schema_mysql.sql`
- **建议**：保留末尾迁移，在文件头加一句“这些列/表已废弃，由末尾迁移删除”。
  加上注释

### 60. `.env` 与 SQL 仍需部署时手动处理

- [ ] **问题**：`.env` 被 git 忽略，本轮的 `PORT`、`EVENT_DAY*`、`THIRD_DAY_RELEASE_TIME` 删除不会随提交走；现有数据库需要执行 SQL 末尾的迁移段。

- **影响**：换机器/重新部署时可能仍用旧端口、旧赛程，或缺少 `gender` 等字段。
- **位置**：`.env`、`database/schema_mysql.sql`
- **建议**：把 `.env` 变更和“执行 SQL 末尾 2026-11-05 段”写进部署清单。
- 创建env example

---

## 附：复核后确认没有问题的部分

- 20 个项目的类别映射与规则表 p.4–5 颜色图例一致（Individual / Team / House）。
- 积分表 25/20/15、50/45/40、75/65/55 一致。
- B3/C5 的 1.5 倍名次加成：Team/House 全加，个人仅男子；参与分 ×2 仍为人工录入。
- 通用对阵/足球/象棋的 12 → 6 → 3 → 循环赛结构。
- 400m 决赛、125m、田径/游泳接力、足球 3/1/0、美食三轮累计。
- 赛程/开始时间/发布时间已入库，Day 6 结果锁定。
- Docker schema 路径与端口、2026 规则表归档。

## 附：与上一份清单的关系

- `info/Known_Issues_2026.md`：编号 1–38，记录第一轮审查的问题及处理批注。
- 本文件：编号 39–60，只记录第二轮新发现，不重复 1–38。
- 若某条在后续被确认或修复，建议在本文件对应条目的 checkbox 上打勾，并补一行处理说明。
