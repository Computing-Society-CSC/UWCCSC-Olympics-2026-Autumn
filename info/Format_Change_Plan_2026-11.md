# 2026-11 个人项目赛制变更 — 实施计划

> 依据：`Most updated match up schedule 2026 olympics 1.pdf`（19 页，2026 版对阵表）
> 编写日期：2026-11-08（Day 0，活动 11-09 开始）
> 状态：**P0 / P1 / P2 已实施（2026-11-08）；P3 未开始**，详见 §11
> 关联文档：[Known_Issues_2026_Round2.md](Known_Issues_2026_Round2.md)、[Rule_Update_2026-11-08.md](Rule_Update_2026-11-08.md)

---

## 0. 结论摘要（先看这一段）

1. **PDF 里 19 个项目，只有 4 个个人项目真正改了赛制**：羽毛球、网球、乒乓球、掰手腕，从「1 个混合事件 + 12 宿舍签」改成「男 / 女两个独立事件 + 男子 10 人签 / 女子 14 人签」。
2. 足球、篮球、排球、飞盘、躲避球、拔河、象棋、射箭、飞镖**与现有实现一致**；田径晋级逻辑也一致，只有项目名需对齐（125m → 200m 等）；游泳预赛形式不同（12 泳道 → A/B/C 三组）。
3. **Day 1（11-09）已知的项目（躲避球）属于「不需要改动」的那一类**；足球、拔河、射箭/飞镖、象棋等 12 人制项目同样不受影响。改动最急的女网在 11-11，男网在 11-12。
4. 因此建议**分两段上线**，不要把所有改动压进今晚：
   - **今晚（11-08）**：只做零风险的 **P0**（建 8 个性别事件 + 席位名录），12 人制项目全部保持现状上线；
   - **11-10 ~ 11-11 上午**：完成 **P1/P2**（席位模型 + 10 人制 + 14 人制 + 4 人淘汰阶段）。
5. 「同宿舍两位选手各算各的」这一条（已确认）**无法用现有的 `house → 名次` 字典表达**，必须引入 `event_placements` 列表；这是本次唯一不可回避的结构性改动。

---

## 1. 来源与已确认决策

### 1.1 已确认（用户 2026-11-08 确认）

| # | 问题 | 结论 |
|---|---|---|
| 1 | 10 / 14 人名额来源 | 男子 = 12 宿舍 − B3 Baile − C5 Efie；女子 = 12 宿舍 + 2 个额外席位 |
| 2 | 同宿舍两名选手如何计分 | **各算各的**：两人分别排名、分别拿名次分，同一宿舍可同时获得两个名次分 |
| 3 | 轮空人选 | 按**第 1 轮分差最大者**（不是按图上固定槽位） |

### 1.2 尚未确认（不阻塞 P0，阻塞 P2 的初始数据）

- 女子 14 人每个项目多出的 2 个席位具体归属（见 §2.3，目前按 PDF 每页手抄）。
- 皮划艇、美食大赛未出现在 PDF 中，是否仍按原赛制举办。
- 游泳预赛是否改为 A/B/C 三组录入。
- 田径是否新增 200m、是否把 4×100m 改为 100m 接力、跳远是否按性别分名次。

### 1.3 明确不做（本期）

- 并列处理细则（3 人循环三方同分、半决赛平局、掰手腕分差定义等）——本期一律保留现有「手工名次覆盖」入口。
- 报名 / 名单 / 性别校验（沿用 [Rule_Update_2026-11-08.md](Rule_Update_2026-11-08.md) 的「线下管理」口径）。

---

## 2. 赛制变更清单

### 2.1 与现有实现一致的（不改）

| 项目 | PDF 赛制 | 现有实现 |
|---|---|---|
| 足球 | 12 → 6 → 3 人循环 | `football_round1/2/3`，一致 |
| 篮球 / 排球 / 飞盘 / 躲避球 / 拔河 | 12 → 6 → 3 人循环 | `general_matches` round 1/2/3，一致 |
| 象棋 | 12 → 6 → 3 队循环（三棋盘） | `chess_matches` + `chess_boards`，一致 |
| 射箭 / 飞镖 | 12 人资格赛 → 前 4 → 半决赛(1v4 / 2v3) → 季军赛 + 决赛 | `archery_darts_qualifying` + `archery_darts_finals`，一致 |
| 田径 60/200/400/800 | 3 组（A/B/C 组）× 4 道 → 各组第一 + 3 个最快 → 6 人决赛 | `_compute_track_field_qualifiers`，结构一致（项目名需对齐，见 §2.4） |
| 游泳 | A/B/C 三组预赛 → 各性别前 6 决赛 | `_ensure_swimming_heats` 目前是 12 泳道单场（见 §2.4） |

### 2.2 四个个人项目：男女拆分

拆成 8 个事件（`event_type='general'`，各自 `general_type` 不变，`gender` 设为 Male / Female）：

| 事件 | 签型 | 场次数 |
|---|---|---|
| Badminton (Male) | 10 人：5 → 2 + 轮空 → 3 人循环 | 10 |
| Badminton (Female) | 14 人：7 → 3 + 轮空 → 半决赛 → 季军赛 + 决赛 | 14 |
| Tennis (Male) | 同上（10 人） | 10 |
| Tennis (Female) | 同上（14 人） | 14 |
| Table Tennis (Male) | 同上（10 人） | 10 |
| Table Tennis (Female) | 同上（14 人） | 14 |
| Arm Wrestling (Male) | 同上（10 人） | 10 |
| Arm Wrestling (Female) | 同上（14 人） | 14 |

**男子 10 人流程（以 PDF 场次编号）**

```
第 1 轮  Game 1–5      5 场
第 2 轮  Game 6–7      2 场；第 1 轮分差最大者 = W3，轮空直通
第 3 轮  Game 8–10     3 人循环赛（W1、W2、W3）
```

**女子 14 人流程（以 PDF 场次编号）**

```
第 1 轮  Game 1–7      7 场
第 2 轮  Game 8–10     3 场；第 1 轮分差最大者 = W4，轮空直通
半决赛   Game 11–12    2 场（W1 vs W2、W3 vs W4）
季军赛   Game 13
决赛     Game 14
```

### 2.3 席位（entrant）规则

- 男子：10 席 = 12 宿舍去掉 B3 Baile、C5 Efie（4 个项目完全一致，可从 PDF 逐页核对）。
- 女子：14 席 = 12 宿舍 + 2 个额外席位，**每个项目不同**，不能由规则推导：

| 女子项目 | 多出的席位（按 PDF 读数） |
|---|---|
| Tennis (Female) | Baile (B3)、Bari (A3)、Efie (C5)；**Ohana (C6) 未参赛** |
| Table Tennis (Female) | Baile (B3)、Efie (C5) |
| Arm Wrestling (Female) | Baile (B3)、Efie (C5) |
| Badminton (Female) | Baile (B3)、Ikhaya (A4)（该页读数待复核） |

> ⚠️ 上表来自 PDF 图像识读，用户暂未确认。P0 阶段由管理员按 PDF 手抄录入，不做自动推导。

### 2.4 其余需对齐项（低风险，可排在 P3）

- 游泳：`_ensure_swimming_heats`（[routes_management.py:1007](../backend/routes_management.py#L1007)）当前固定 12 泳道单场；PDF 为 A/B/C 三组各 4 人。可选方案：改成 3 组 × 4 道（复用田径 heat 模板结构）。
- 田径：`management_create_event` 的选项为 60m / 125m / 400m / 800m / 4×100m；PDF 为 60m / 200m / 400m / 800m / 100m 接力。需新增 `200m`、把 `4x100m` 改为 `100m relay`（或加别名，避免旧数据失效）。
- 跳远：PDF 写「混合项目，女子组 / 男子组各一轮」。需确认是同一事件内分性别排名，还是拆成两个事件。

---

## 3. 上线倒排（按比赛日期排优先级）

| 日期 | 当天项目 | 需要的代码能力 | 状态 |
|---|---|---|---|
| 11-09 (Day 1) | 躲避球（PDF 明确写 11-09）；足球、拔河、射箭/飞镖、象棋等 12 人制项目即使排在 Day 1 也无需改动 | 现有代码即可 | ✅ 已具备 |
| 11-10 | 田径、游泳等 | 现有代码 + 项目名对齐 | ⚠️ P3 |
| 11-11 | **Female Tennis**、其余女子个人项目 | 14 人签 + 4 人淘汰 | ❌ 待开发（P2） |
| 11-12 | **Male Tennis**、其余男子个人项目 | 10 人签 + 3 人循环 | ❌ 待开发（P1） |
| 11-14 | 决赛日 / 结果解锁 | 现有逻辑 | ✅ |

**排期原则**：Day 1 的项目零改动，先保证 11-09 不出事故；个人项目改动集中在 11-10 夜间 ~ 11-11 上午完成。

### 3.1 今晚（11-08）只做 P0 —— 0.5 天，零代码风险

- [ ] 建 8 个事件（Male/Female × 羽毛球/网球/乒乓球/掰手腕），`category='Individual'`、`gender` 正确、时间地点按 PDF。
- [ ] 建事件时补「同项目同性别重复建」提示（对应 Known_Issues #47）。
- [ ] 基线回归：12 人制 general / 足球 / 象棋 / 射箭 各开一页确认正常。

### 3.2 11-10（P1，已完成）—— 10 人制打通

- [ ] 席位模型 + 名次列表 + `plan_for()`。
- [ ] 男子签端到端：录 10 席 → R1 5 场 → 轮空 → 3 人循环 → 名次写入。
- [ ] 验收：男子 10 人四项可完整跑通，12 人制项目行为不变。

### 3.3 11-11 上午（P2，已完成）—— 14 人制 + 4 人淘汰

- [ ] 新增 `final4` 阶段页（半决赛 / 季军赛 / 决赛）。
- [ ] 公共成绩页按阶段动态渲染。
- [ ] 验收：女网可完整跑通 + 公共页可读。

### 3.4 若 P1/P2 无法按期完成 —— 手工兜底（见 §7）

---

## 4. 目标模型

### 4.1 新增表

```sql
CREATE TABLE event_entrants (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    event_id    INT NOT NULL,
    slot_no     INT NOT NULL,          -- 席位序号 1..N，决定签位顺序
    house_id    VARCHAR(8) NOT NULL,
    player_name VARCHAR(120) NULL,     -- 显示名，如 "Baile (2)"
    seed        INT NULL,              -- 初始种子，可空
    status      VARCHAR(20) NOT NULL DEFAULT 'active',
    extra       JSON NULL,
    UNIQUE KEY uq_entrants_event_slot (event_id, slot_no),
    KEY ix_event_entrants_event_id (event_id),
    KEY ix_event_entrants_house_id (house_id),
    CONSTRAINT fk_event_entrants_event FOREIGN KEY (event_id) REFERENCES events (id),
    CONSTRAINT fk_event_entrants_house FOREIGN KEY (house_id) REFERENCES houses (id)
);

CREATE TABLE event_placements (
    id         INT AUTO_INCREMENT PRIMARY KEY,
    event_id   INT NOT NULL,
    position   VARCHAR(8) NOT NULL,    -- '1st' / '2nd' / '3rd'
    entrant_id INT NULL,
    house_id   VARCHAR(8) NOT NULL,    -- 冗余，便于积分
    label      VARCHAR(120) NULL,      -- 同宿舍第二人用于区分
    KEY ix_event_placements_event_id (event_id),
    CONSTRAINT fk_event_placements_event FOREIGN KEY (event_id) REFERENCES events (id),
    CONSTRAINT fk_event_placements_entrant FOREIGN KEY (entrant_id) REFERENCES event_entrants (id),
    CONSTRAINT fk_event_placements_house FOREIGN KEY (house_id) REFERENCES houses (id)
);
```

**为什么必须有 `event_placements`**：现有名次存为 `events.extra['final_ranking'] = {house_id: '1st'}`（[routes_management.py:2205](../backend/routes_management.py#L2205)），键是宿舍，物理上无法容纳「B3 同时是 1st 和 3rd」。改成列表后同宿舍可占两行，积分各发一次。

### 4.2 复用与扩展

- `general_matches` 增加 `entrant1_id / entrant2_id`（FK `event_entrants`）。`house1_id / house2_id` 保留为派生冗余列（公共页、积分仍按宿舍），但**同宿舍对阵时不能再作为唯一标识**。
- `events.extra['format']` 存配置：`{draw_size, plan_key, bye_rule:'points_diff'}`，不新增列。
- `events.manual_*_player_id` 保留不动（事件列表、首页在用），填入对应名次席位的宿舍代表。

### 4.3 赛制由人数推导，不写死

新增 `backend/formats.py`：

```python
def plan_for(draw_size):
    """12 -> 6/3/RR3；10 -> 5/(2+bye)/RR3；14 -> 7/(3+bye)/SF/Bronze/Gold"""
```

配对、轮空候选、下一阶段生成全部读 `plan`，不再出现「必须恰好 3 个胜者」这类硬编码（现见 [routes_management.py:2791](../backend/routes_management.py#L2791)）。

### 4.4 轮空算法

1. 第 1 轮全部完成后，取每场胜者的分差；
2. 分差 = `points_for − points_against`，沿用现有 `_compute_general_standings` 口径（羽毛球用 `set_scores` 每局得分累加，见 [routes_management.py:2840](../backend/routes_management.py#L2840)）；
3. 分差最大者获得轮空，页面显示推荐值并允许管理员覆盖（并列时人工指定，本期不做 RPS）。

---

## 5. 文件级改动清单

### 后端

| 文件 | 改动 |
|---|---|
| [backend/core.py](../backend/core.py#L164) | 新增 `EventEntrant`、`EventPlacement` 模型；`MatchMixin` 增加 entrant 列（仅 GeneralMatch 使用） |
| `backend/formats.py`（新） | `plan_for()`、`pair_round()`、`bye_candidate()` |
| [backend/helpers.py](../backend/helpers.py#L47) | 新增 `event_placements(event)` 统一读取名次（列表 + 兼容旧 map） |
| [routes_management.py:2693-3368](../backend/routes_management.py#L2693-L3368) | general 段：新增席位页 `/general/<id>/entrants/`；R1 行数改为 plan；R2 增加轮空卡片；新增 `/general/<id>/final4/`；`_generate_general_round2/3` 改为读 plan；`_compute_general_standings` 改为按 entrant 聚合；`_apply_final_ranking` 改写为写 `event_placements` |
| [routes_management.py:173](../backend/routes_management.py#L173) | `_build_house_points_breakdown` 支持同一宿舍多条名次（依次累加） |
| [routes_management.py:323](../backend/routes_management.py#L323) | create-event 增加重复事件提示 |
| [routes_public.py:217](../backend/routes_public.py#L217) | 公共端积分逻辑同步（这份是复制实现，必须一起改） |
| [database/schema_mysql.sql](../database/schema_mysql.sql#L673) | 文件末尾追加迁移段（沿用现有追加风格） |

### 前端

| 文件 | 改动 |
|---|---|
| `management_general_entrants.html`（新） | 席位录入：宿舍 + 显示名 + 签位顺序，支持一键按 10/12/14 生成空行 |
| [management_general_round1.html:24](../frontend/management_general_round1.html#L24) | 固定 6 行 → 按 plan 行数；下拉从「宿舍」改为「席位（宿舍 + 选手名）」 |
| [management_general_round2.html](../frontend/management_general_round2.html) | 新增轮空卡片（推荐分差最大者 + 可改） |
| `management_general_final4.html`（新） | 半决赛 / 季军赛 / 决赛三块 |
| [management_general_round3.html](../frontend/management_general_round3.html) | 保留，仅用于 3 人循环 |
| [results_general_team_detail.html:52](../frontend/results_general_team_detail.html#L52) | 写死的 Round 1/2/3 → 按阶段循环渲染；显示 `Baile (2)` 区分同宿舍 |
| [management_create_event.html:139](../frontend/management_create_event.html#L139) | 重复事件提示文案 |

规模：约 10 个文件、800–1200 行，另有 1 段 SQL 迁移。

---

## 6. 迁移与兼容

1. 迁移脚本为每个已有 `event_type='general'` 事件补 12 个席位（按 `house_order`），使行为与现状一致。
2. 旧数据：把 `events.extra['final_ranking']` 转成 `event_placements`（每事件最多 3 行）。
3. 读取优先级：`event_placements` > `extra['final_ranking']` > `manual_*_player_id`。这样 P1 上线后老事件仍能正确算分。
4. 回滚：新表与新列均为增量；回滚只需 `DROP` 两张新表、忽略新列，旧代码路径不受影响。

---

## 7. 手工兜底 SOP（若 P1/P2 未赶上）

适用于任何「代码没准备好、但比赛必须开始」的情况：

1. 在管理端正常建 Male / Female 两个事件（P0）。
2. 比赛结果由裁判线下按 PDF 签表执行。
3. 管理员在事件页直接录入最终名次；若同一宿舍占两个名次，走 §4.1 的 placements 列表（P1 之前可临时由管理员在 `events.extra` 手工写入列表形式，页面暂不显示明细）。
4. 公共页只显示「成绩将在赛后公布」，不影响比赛进行。
5. 任何未完成的自动配对，一律用「手工建比赛行」补齐，不阻塞赛程。

---

## 8. 风险

| 风险 | 影响 | 缓解 |
|---|---|---|
| 改动动到 12 人制共享代码 | Day 1 项目出错 | 12 人制走「无席位行 → 自动补 12 席」路径，行为必须逐页回归 |
| 女子席位名单未确认 | 14 人签录错 | P0 按 PDF 手抄，页面显示「席位来源：PDF 第 N 页」 |
| 两人同宿舍互相对阵 | standings 以 house 为键会合并 | standings 改为按 entrant 聚合；公共页仅展示 |
| 一晚改完 10 个文件 | 引入回归且无人力回归 | 按 §3 分两段，今晚只做 P0 |
| 游泳/田径口径未定 | Day 2/3 录入方式不符 | 这两项排在 P3，且可继续沿用 12 泳道/现行项目名 |

---

## 9. 验收清单

**P0（今晚）**

- [ ] 8 个新事件出现在事件列表，`gender` 正确。
- [ ] 12 人制 general 事件打开 Round 1/2/3 与改动前一致。
- [ ] 足球、象棋、射箭页面正常。
- [ ] 建重复事件时出现提示。

**P1（10 人制）**

- [ ] 男子事件可录 10 席，R1 自动 5 场。
- [ ] R2 自动推荐分差最大者为轮空，人工可改。
- [ ] R2 完成后自动生成 3 人循环。
- [ ] 同一宿舍两个名次的积分各发一次（总分核对）。

**P2（14 人制）**

- [ ] 女子事件可录 14 席（含同宿舍 2 人）。
- [ ] R1 7 场 → R2 3 场 + 轮空 → 半决赛 → 季军赛/决赛。
- [ ] 公共成绩页按阶段显示，同宿舍两人可区分。

---

## 10. 待确认（不阻塞 P0）

1. 女子 14 人各项目额外席位的最终名单（PDF 读数见 §2.3）。
2. 皮划艇、美食大赛是否仍举办。
3. 游泳是否改 A/B/C 三组录入。
4. 田径 200m / 100m 接力是否新增与改名；跳远是否按性别分名次。

---

## 11. 实施进度（2026-11-08）

### 11.1 已完成

**P0 — 已上线**

- 新建 8 个事件（`general` / `Individual`，`gender` = Male / Female），并预置 `events.extra.format.draw_size`（男子 10、女子 14）：

  | 事件 | 日期（**占位，待确认**） | 时间 | 场地 | 签位 |
  |---|---|---|---|---|
  | Badminton (Female) | 2026-11-11 | 16:30–19:30 | Level 3 Sports Center | 14 |
  | Badminton (Male) | 2026-11-12 | 16:30–19:30 | Level 3 Sports Center | 10 |
  | Tennis (Female) | 2026-11-11 | 14:30–17:30 | Tennis Court | 14 |
  | Tennis (Male) | 2026-11-12 | 16:30–19:30 | Tennis Court | 10 |
  | Table Tennis (Female) | 2026-11-11 | 14:30–17:00 | Level 3 Sports Center | 14 |
  | Table Tennis (Male) | 2026-11-12 | 14:30–17:00 | Level 3 Sports Center | 10 |
  | Arm Wrestling (Female) | 2026-11-11 | 17:30–20:00 | Canteen | 14 |
  | Arm Wrestling (Male) | 2026-11-12 | 17:30–20:00 | Canteen | 10 |

  日期说明：PDF 只标明女网 11-11、男网 11-12；其余 6 个页面没有日期，按性别与其网球项目同一天创建。**确认赛程后在管理端 Edit 页改日期即可**，不影响签位与录入。

- 建事件时的重复提示：同 `general_type` + `gender` 已存在，或同名同性别事件已存在时，创建后弹出警告（对应 Known_Issues #47）。

**P1 — 已上线（10 人制端到端）**

- 新增 `event_entrants` / `event_placements` 两张表与 `general_matches.entrant1_id / entrant2_id`。
- 新增 `backend/formats.py`：`plan_for(10 | 12 | 14)` 推导阶段（12 → 6/3/RR3；10 → 5/(2+bye)/RR3；14 → 7/(3+bye)/SF/Bronze/Gold）。
- 新增管理页 `Entrants`：选择 10 / 12 / 14 签位，逐格填宿舍与选手名，支持同宿舍两个席位（自动编号 Baile 1 / Baile 2）。
- Round 1：按 `draw_size` 生成 5 / 6 / 7 场，下拉为「席位」。
- Round 2：胜者数为奇数时自动按「第 1 轮分差最大者」轮空，页面上可改选并重建；轮空以单边比赛行保存，因此后续流程不变。
- Round 3：3 人循环按席位生成；名次写入 `event_placements`。
- 积分：同一宿舍两个名次各发一次（已验证 B3 拿 1st+3rd 得 40 分）；旧事件仍走 `extra['final_ranking']` 路径，行为不变。
- 公共端：`results/general-team` 与房屋积分明细同步支持席位名次。

**P2 — 已上线（14 人制半决赛/季军赛/决赛）**

- 新增管理页 `Semis & Finals`（`/management/general/<id>/final4/`）：半决赛 2 场 → 季军赛 + 决赛。
- Round 2 完成后自动生成半决赛并跳转；半决赛 4 人 = 3 场胜者 + 轮空者，顺序与 PDF 的 W1–W4 一致。
- 半决赛全部完成后自动生成季军赛（两名负者）与决赛（两名胜者）。
- 决赛 + 季军赛完成后自动写名次：决赛胜者 1st、负者 2nd、季军赛胜者 3rd；支持同宿舍两人各占一个名次。
- 若赛后改了半决赛结果，页面会提示「与当前季军赛/决赛参赛者不一致」，并给一个「Rebuild semifinals」按钮重建。
- 公共成绩页改为按事件赛制动态渲染阶段：10/12 人制显示 Round 1 / Round 2 / Round Robin(+积分榜)，14 人制显示 Round 1 / Round 2 / Semifinals / 3rd Place Match / Final；名次卡来自 `event_placements`（含 `Baile 1 / Baile 2` 标签），最后一日锁定期间显示 TBD。
- 事件列表：14 人制显示「Semis & Finals」，不再显示无用的 Round 3；14 人制误开 Round 3 会重定向到 Semis & Finals。

### 11.2 数据库

`database/schema_mysql.sql` **仅在末尾追加**了 `2026-11-08` 段落（建两张新表 + 给 `general_matches` 加两列，幂等）。P2 不需要新的数据库改动。
⚠️ 该段落**必须先于新代码执行**，否则 ORM 找不到新列，general 页面会报错。执行方式：

```bash
python -c "..."   # 或直接从 “Schema change: 2026-11-08” 注释行截取到文件末尾执行
```

（文件前半段在既有库上重跑会因历史 `houses.points` 已被删除而中断，这是既有问题；本次只跑末尾段落即可。）

### 11.3 验证

已用 Flask test client 对真实数据库跑了三组冒烟测试（脚本在临时目录，未入库）：

1. **10 人制流程**：录 10 席 → R1 5 场 → 分差最大者轮空 → R2 3 行含轮空 → R3 3 场循环 → 名次与积分；arm wrestling「胜者由席位决定」；14 席同宿舍双人（Baile 1 / Baile 2）+ 同宿舍两名次各计分。
2. **14 人制流程**：录 14 席 → R1 7 场 → 轮空（最大分差 Efie 1）→ R2 3 场 + 轮空 → 半决赛 2 场 → 季军赛 + 决赛 → 三行名次（Bari 1st / Bandele 2nd / Baile 1 3rd）→ 事件状态置完成 → 公共页出现 Semifinals / 3rd Place Match / Final。
3. **渲染测试**：所有既有事件的 general / football / chess / archery / track / eating 管理与公共页；10 人制公共页显示 Round Robin，14 人制显示三阶段淘汰。

### 11.4 手动对阵（2026-11-08 追加）

自动生成仍是默认行为，另外在每个「下一轮」页面加了一个**折叠的**手动对阵面板，两者并存：

| 页面 | 面板 | 可选内容 |
|---|---|---|
| Round 2 | 「Set the Round 2 pairings manually」 | 每场的两个对阵方 + 轮空者（有轮空的赛制） |
| Semis & Finals | 「Set the semifinal pairings manually」 | 两场半决赛的对阵方 |

- 面板**默认折叠**，不打开就完全走原有自动逻辑（R1 比赛顺序配对 + 分差最大者轮空）。
- 展开后预填**当前对阵**（R2 未生成时预填自动方案），改完保存即按手填顺序重建。
- 保存会删除该轮及之后所有轮次与其成绩，并清掉已发名次分（页面有提示文案）。
- 校验：每个晋级者必须且只能出现一次、不能自己打自己、轮空必须是晋级者之一；不满足则报错且不改动现有对阵。
- 适用范围不限 10/14 人制：12 人制 general（6 胜者 → 3 场）也可以手动改签。

**就地改签（2026-11-12 追加）**

- 10/14 人制的 Round 2 页面新增「Adjust the actual Round 2 matchups (keeps existing results)」面板。
- 只改第二轮比赛行的对阵方与轮空者，**不删除第二轮**；未改动的场次保留原成绩，换人的场次清空比分并回到待录入状态。
- 可勾选「Also clear later rounds」同时删除后续轮次与名次分；不勾选则保留后续数据，由管理员自行决定是否重建。
- 保存后在 `events.extra['round2_manual']` 留下标记；公共赛程仍按管理端实际对阵渲染。
- 与上面的「重建式」手动对阵面板并存：有成绩需要修正时用就地改签，需要重新生成整轮时用原面板。

**轮空并列（2026-11-08 追加）**

- 分差最大者唯一时：自动给他轮空，页面显示「姓名 (+分差)」。
- 分差最大者并列时：**不再自动挑**。签表仍会生成，但轮空退化为「第 1 轮顺序里第一个胜者」，页面横幅会写明「并列于 +X：A、B、C」以及当前轮空归属，并给出选择框；管理员改一下（或线下剪刀石头布后改）即可。
- 所有比赛分差都为 0（例如掰手腕只记胜负）时按同样的并列逻辑处理。
- 也可以**提前在 Round 1 页指定**：比分表下方「Round 2 bye (optional)」下拉只列出已结束比赛的胜者，选好后在 Round 1 打完时直接生效；未完成时保存会先记住选择（events.extra.pending_bye_key），下次打开仍保留。
- 若所选的人最终没晋级（例如后来改比分把他改成负），生成时会提示「所选轮空不是晋级者」并回退为自动规则。
- 程序不自动做剪刀石头布。

### 11.5 Round 1 直接录名单（2026-11-08 追加）

14 / 10 人制事件的 Round 1 现在本身就是签表录入页，不再必须先跑一遍 Entrants 页：

- 每个对阵行＝两个「宿舍下拉 + 参赛者姓名（选填）」，行数等于该赛制第一轮场数（14 人 7 行、10 人 5 行）。
- 对阵**不预填**：新签表的宿舍下拉默认是「Select house…」，必须逐场自己选（只有已保存过席位的事件才会回显）。
- 保存时按行顺序写入席位：第 1 行左＝slot 1、右＝slot 2，第 2 行左＝slot 3……因此**行的先后就是签表顺序**。
- 同一宿舍可以重复选择（例如 B3 的两人），下拉不再互相禁用；仅要求每场两边都选了宿舍。
- 姓名填了就会显示为「姓名 (宿舍)」，例如 Alice (Baile)；不填则回退为宿舍名（同宿舍两人自动编号 Baile 1 / Baile 2）。
- 再次打开该页会按已存席位预填宿舍与姓名，可直接改；保存会按新内容重写席位（已有比赛后该表单不再出现，改为录比分）。
- 签位数量由**项目类型 + 性别自动决定**（羽毛球/网球/乒乓/掰手腕：男 10、女 14、混合 12），页面上不再需要手动切换；新建事件时也会自动写入该设置。
- **只有 14 人制（女子）签表才显示姓名输入框**；10 人制与 12 人制只需选宿舍。
- 旧 Entrants 页已删除：/general/<id>/entrants/ 现在只是跳回 Round 1 的兼容重定向，避免旧书签 404。
- **参赛者姓名只在 Round 1 的签表里输入**；后续轮次只读显示「姓名 (宿舍)」，例如 Alice (Baile)（没填姓名时回退为宿舍名，同宿舍两人编号 Baile 1 / Baile 2）。

### 11.6 清除成绩 / 回到签表（2026-11-08 追加）

每一轮页面底部都有「Clear …」按钮（红色虚线框，带二次确认），删除**该轮及之后所有轮次**和已发名次分，更早的轮次与席位保留：

| 页面 | 删除范围 | 之后 |
|---|---|---|
| Round 1 | R1 + R2 + R3/SF/季军/决赛 + 名次 | 回到签表，宿舍与姓名预填，可改人后重新保存 |
| Round 2 | R2 及其后 | 保留 R1；重新保存 R1 或用手动对阵面板可重建 R2 |
| Round 3 | R3 + 名次 | 保留 R1、R2 |
| Semis & Finals | SF + 季军赛 + 决赛 + 名次 | 保留 R1、R2；页面给「Generate semifinals from Round 2」按钮（清除后不会自动重建） |

顺带修复：Round 1 / Round 2 里有循环变量叫 key，覆盖了 URL 里的管理密钥，导致部分保存后的跳转地址变成 /e<id>/... 从而落到 404（点 404 页的「Go to Homepage」就表现为“跳到首页”）。现已改名并加注释。

### 11.7 记分口径（2026-11-08 追加）

- 羽毛球每局比分：**0 分留空**，不再预填 N/A。留空即为 0（例如 21-0 只填 21）；两边都留空表示该局未进行，直接跳过。
- 错误提示同步改为「Use a number for the score, or leave it blank for 0.」。
- 校验失败时不再说「修复高光项」，而是直接列出原因，例如 Not saved: badminton sets cannot be tied; use a number for the score, or leave it blank for 0.；字段下方同时显示同样的错误文字。

### 11.8 剩余（P3 及以后）

- 游泳 A/B/C 三组预赛、田径 200m / 100m 接力改名、跳远性别分组（P3）。
- 并列细则（3 人循环同分、半决赛平局、掰手腕分差定义）仍走人工名次入口。
- 女子 14 人各项目额外席位的最终名单待确认（§2.3）。

