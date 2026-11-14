# 2026-11-14 规则变更：取消 Team 类项目的全女 House 1.5 倍加分

## 结论

自 2026-11-14 起，全女生宿舍（`B3 Baile`、`C5 Efie`）在 **Team** 类项目中不再获得名次积分的 1.5 倍加成，按基础分计。其余加成保留：

| 类别 | B3/C5 是否 ×1.5 | 说明 |
| --- | --- | --- |
| Team | 否（本次取消） | 篮球、排球、足球、飞盘、射箭、田径接力、游泳接力、速度象棋 |
| House | 是 | 拔河、躲避球 |
| Individual | 仅男子项目 | 女子项目不加成；旧数据无 `gender` 时按事件名称回退判断 |

积分基础表不变：Individual 25/20/15，Team 50/45/40，House 75/65/55。

## 历史成绩

本次采用**全部按新规则重算**：积分在页面渲染时实时计算，没有落库快照，因此部署后所有已录 Team 项目的 B3/C5 名次分立即按新规则显示，排行榜会变化。这是本次确认的预期行为，不做历史冻结、不加兼容标记。

每处 Team 名次的变化：

| 名次 | 原 B3/C5 得分 | 新得分 | 变化 |
| --- | ---: | ---: | ---: |
| 1st | 75 | 50 | −25 |
| 2nd | 67.5 | 45 | −22.5 |
| 3rd | 60 | 40 | −20 |

参与分仍由管理员手工录入，`B3/C5` 的参与分 ×2 不受本次影响。

## 代码改动

- [`backend/helpers.py`](../backend/helpers.py)：`calculate_points()` 的加成分支由 `category in ['Team', 'House']` 改为 `category == 'House'`。
- [`tests/test_scoring.py`](../tests/test_scoring.py)：锁定 Team 不再加成、House 与个人男子仍加成、女子个人不加成。
- 文案：[`README.md`](../README.md)、[`frontend/management_create_event.html`](../frontend/management_create_event.html)。
- 未修改 `Dockerfile`、`docker-compose.yml`、依赖、数据库结构或任何成绩数据；无需 schema 迁移。

## 上线前核对（只读）

```sql
-- 类别分布
SELECT category, COUNT(*) FROM events GROUP BY category;

-- 已用 entrant 名次记录的受影响 Team 项目
SELECT e.id, e.name, e.start_time, p.position, p.house_id, p.label
FROM events e
JOIN event_placements p ON p.event_id = e.id
WHERE e.category = 'Team' AND p.house_id IN ('B3', 'C5')
ORDER BY e.start_time, e.id, p.position;
```

旧的手动前三名路径（仅在无 `event_placements` 时生效）：

```sql
SELECT e.id, e.name, e.start_time,
       '1st' AS position, pl.house_id1 AS house_id, pl.name AS label
FROM events e
JOIN players pl ON pl.id = e.manual_1st_player_id
WHERE e.category = 'Team' AND pl.house_id1 IN ('B3', 'C5')
  AND NOT EXISTS (SELECT 1 FROM event_placements p WHERE p.event_id = e.id)
UNION ALL
SELECT e.id, e.name, e.start_time, '2nd', pl.house_id1, pl.name
FROM events e
JOIN players pl ON pl.id = e.manual_2nd_player_id
WHERE e.category = 'Team' AND pl.house_id1 IN ('B3', 'C5')
  AND NOT EXISTS (SELECT 1 FROM event_placements p WHERE p.event_id = e.id)
UNION ALL
SELECT e.id, e.name, e.start_time, '3rd', pl.house_id1, pl.name
FROM events e
JOIN players pl ON pl.id = e.manual_3rd_player_id
WHERE e.category = 'Team' AND pl.house_id1 IN ('B3', 'C5')
  AND NOT EXISTS (SELECT 1 FROM event_placements p WHERE p.event_id = e.id);
```

旧 `extra.final_ranking` 路径：

```sql
SELECT e.id, e.name, e.start_time, e.extra
FROM events e
WHERE e.category = 'Team'
  AND NOT EXISTS (SELECT 1 FROM event_placements p WHERE p.event_id = e.id)
  AND (
      JSON_EXTRACT(e.extra, '$.final_ranking.B3') IS NOT NULL
      OR JSON_EXTRACT(e.extra, '$.final_ranking.C5') IS NOT NULL
  );
```

把三类查询结果按上表汇总，就是每个宿舍的预期减分。

## 部署与回滚

1. 部署前保存受影响项目清单与各宿舍当前总分。
2. 合并代码，运行 `python -m unittest discover -s tests`。
3. 重建 Web 容器：`docker compose build web && docker compose up -d web`；不要重建或删除 `db` 容器，不要执行 `docker compose down -v`。
4. 核对公开页与管理页的 B3/C5 Team 条目及总分变化。
5. 回滚：还原代码后重新构建 Web 容器即可；本次没有数据库写入，无需数据回滚。
