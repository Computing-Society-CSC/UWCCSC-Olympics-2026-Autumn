# 2026-11-08 规则变更记录：混合宿舍 vs 全女生宿舍

> 来源：`RuleBook/2026 Rule Updates - Mixed vs All-Girls.docx`（附件《Olympics Rule Updates 2.docx》）
> 适用范围：混合宿舍（mixed house）对阵全女生宿舍（all-girls house）的比赛
> 全女生宿舍：**B3 Baile、C5 Efie**

## 一、规则摘要

### 1. 团体项目报名

- 全女生宿舍的参与者最多报名 **2 个团体项目**。
- 该报名限制不适用于对阵全女生宿舍的混合宿舍。

### 2. 足球 / 篮球 / 排球 / 飞盘

混合宿舍应准备全女生阵容；若不派全女生阵容，适用以下特殊规则。

**足球**

- 混合宿舍场上最多 2 名男球员，其中 1 人必须是门将。
- 混合宿舍可有 3 名替补：1 男 2 女。
- 全女生宿舍守小球门，且其进球按双倍计分。
- 比赛开始后男女球员比例不得改变。

**篮球**

- 全女生宿舍可选择 6 号或 7 号球。
- 混合宿舍场上最多 1 名男球员，且该球员不得在禁区内得分。
- 双方女球员得分均按双倍计。

**排球**

- 混合宿舍参加该项目的男球员最多 2 名。
- 男球员必须控制扣球力量；裁判可根据情况将球员罚下。

**飞盘**

- 混合宿舍场上最多 2 名男球员。
- 全女生宿舍得分按双倍计。

### 3. 宿舍项目（躲避球、拔河）

- 最多 1 名老师参加，并占用 1 个球员名额。
- 全女生宿舍可额外增加 3 名球员。

### 4. 个人项目

- 女子选手不再与男子选手同场竞技。
- 报名男子项目的女子选手，改为参加对应女子项目，并作为额外参赛者。

## 二、网站的处理方式

本次只做**规则展示与提示**，不做报名、性别校验和比分自动换算：

- 管理页与成绩页显示新规则文案。
- 比赛卡上用 `All-girls` 徽章标出全女生宿舍一方。
- 成绩页提示“比分可能已按全女生 / 女球员翻倍规则调整”。
- 个人项目只在建/编辑事件表单中提示，不阻止 Mixed、不自动转移报名。
- 报名上限、老师名额、全女生 +3 人均由 CORE 线下管理。

### 手工记分口径

| 项目 | 录入方式 |
| --- | --- |
| 足球 | 全女生宿舍进球 ×2 后录入最终比分；点球大战不翻倍 |
| 飞盘 | 全女生宿舍得分 ×2 后录入最终比分 |
| 篮球 | 记录双方总分与女球员得分，`最终比分 = 总分 + 女球员得分` 后录入 |
| 排球 | 只执行男球员人数 / 扣球限制，比分不变 |

## 三、本次修改的文件

- [`backend/core.py`](../backend/core.py)：新增 `ALL_GIRLS_HOUSE_IDS`，并通过模板上下文注入。
- [`backend/helpers.py`](../backend/helpers.py)：B3/C5 名次加成改用统一常量。
- [`frontend/base.html`](../frontend/base.html)：新增 `.all-girls-tag` 样式。
- [`frontend/management_football_round1.html`](../frontend/management_football_round1.html)、[`round2`](../frontend/management_football_round2.html)、[`round3`](../frontend/management_football_round3.html)：替换足球规则文案，加全女生徽章。
- [`frontend/management_general_round1.html`](../frontend/management_general_round1.html)、[`round2`](../frontend/management_general_round2.html)、[`round3`](../frontend/management_general_round3.html)：更新篮球文案，新增飞盘、排球、躲避球、拔河提示，加全女生徽章。
- [`frontend/management_create_event.html`](../frontend/management_create_event.html)、[`edit_match.html`](../frontend/edit_match.html)：个人项目单性别提示。
- [`frontend/results_football_detail.html`](../frontend/results_football_detail.html)、[`results_general_team_detail.html`](../frontend/results_general_team_detail.html)：翻倍提示，足球比赛卡加全女生徽章。
- [`README.md`](../README.md)：新增 “1c. Mixed vs All-Girls House Rules (2026-11-08)”。
- `RuleBook/2026 Rule Updates - Mixed vs All-Girls.docx`：规则原件归档。

## 四、明确未做的部分

- 未新增 `houses.house_type` 字段，全女生宿舍目前由 `core.ALL_GIRLS_HOUSE_IDS` 常量维护。
- 未在比赛行记录“混合宿舍是否派全女生阵容”，由裁判现场判断。
- 未记录篮球球号，仅在页面提示由全女生宿舍选择。
- 未做报名/名单模块，无法在线上校验 2 个团体项目上限、老师名额、全女生 +3 人。
- 未做个人项目 Mixed 拦截、男女项目配对检查、女子报名自动转移。
- 未做比分自动换算，`score1/score2` 仍为手工录入的最终比分。

## 五、待确认

1. 全女生宿舍是否只有 B3、C5；若还有其它宿舍，改 `core.ALL_GIRLS_HOUSE_IDS` 即可。
2. 足球新规则未提“全女生宿舍无门将”，页面已删除该旧表述；如仍需保留请告知。
3. 篮球“女球员得分 ×2”是否只在混合 vs 全女生场次生效；当前文案按该前提编写。
4. 个人项目是否包含 Food Eating、Arm Wrestling、Darts、Kayaking 等全部 Individual 类别。
5. 足球点球大战是否也按双倍计；当前手工口径按“不翻倍”处理。
