-- 共通判定原典v1.0（2026-11-30）：山残存＝available_tile_count、公開表示牌除外。
-- SQL08: 宣言打牌直後の待ち形、待ち牌種類数、残存枚数の交差集計。
-- DBの8待ち形をそのまま使用。種類数は赤5を通常5と同一牌種として独立分類。
-- 各axis内で排他的分類。異なるaxisを合算しない。該当なしの組合せは欠損。
WITH scopes(scope) AS (
 VALUES ('all'),('player'),('team'),('season'),('stage'),('season_stage'),
 ('player_season'),('player_stage'),('player_season_stage'),
 ('team_season'),('team_stage'),('team_season_stage')
),
b AS MATERIALIZED (
 SELECT r.*,CASE WHEN tile_type_count=1 THEN '1' WHEN tile_type_count=2 THEN '2' ELSE '3+' END AS type_group,
 CASE WHEN reach_position=1 THEN 'first' ELSE 'chase' END AS reach_order_group
 FROM reach_detail r
),
axes AS (
 SELECT reach_event_id,'all' AS axis,'all' AS category FROM b
 UNION ALL SELECT reach_event_id,'shape',waiting_type FROM b
 UNION ALL SELECT reach_event_id,'tile_types',type_group FROM b
 UNION ALL SELECT reach_event_id,'shape_wall',waiting_type||':'||wall_remaining FROM b
 UNION ALL SELECT reach_event_id,'shape_visible',waiting_type||':'||visible_remaining FROM b
 UNION ALL SELECT reach_event_id,'shape_order',waiting_type||':'||reach_order_group FROM b
 UNION ALL SELECT reach_event_id,'order_wall',reach_order_group||':'||wall_remaining FROM b
 UNION ALL SELECT reach_event_id,'order_visible',reach_order_group||':'||visible_remaining FROM b
 UNION ALL SELECT reach_event_id,'tile_types_wall',type_group||':'||wall_remaining FROM b
 UNION ALL SELECT reach_event_id,'tile_types_visible',type_group||':'||visible_remaining FROM b
 UNION ALL SELECT reach_event_id,'shape_types',waiting_type||':'||type_group FROM b
),
counts AS (
 SELECT s.scope,
 CASE WHEN s.scope LIKE 'player%' THEN r.player_id END AS player_id,
 CASE WHEN s.scope LIKE 'team%' THEN r.team_id END AS team_id,
 CASE WHEN INSTR(s.scope,'season')>0 THEN r.start_year END AS start_year,
 CASE WHEN INSTR(s.scope,'stage')>0 THEN r.stage END AS stage,
 a.axis,a.category,COUNT(*) AS reach_count,SUM(r.own_win) AS win_count,
 SUM(r.own_ron) AS ron_count,SUM(r.own_tsumo) AS tsumo_count,
 SUM(r.deal_in_count>0) AS deal_in_count,SUM(r.other_win_count>0) AS other_win_count,
 SUM(r.draw_count>0) AS draw_count,SUM(CASE WHEN r.own_win=1 THEN r.own_agari_points ELSE 0 END) AS agari_points_sum
 FROM axes a JOIN b r ON r.reach_event_id=a.reach_event_id CROSS JOIN scopes s
 GROUP BY 1,2,3,4,5,6,7
)
SELECT c.*,p.name AS player_name,t.name AS team_name,
 100.0*c.reach_count/NULLIF(a.reach_count,0) AS occurrence_pct,
 100.0*c.win_count/NULLIF(c.reach_count,0) AS fulfillment_pct,
 100.0*c.ron_count/NULLIF(c.reach_count,0) AS ron_pct,
 100.0*c.tsumo_count/NULLIF(c.reach_count,0) AS tsumo_pct,
 100.0*c.deal_in_count/NULLIF(c.reach_count,0) AS deal_in_pct,
 100.0*c.other_win_count/NULLIF(c.reach_count,0) AS other_win_pct,
 100.0*c.draw_count/NULLIF(c.reach_count,0) AS draw_pct,
 1.0*c.agari_points_sum/NULLIF(c.win_count,0) AS avg_agari_points
FROM counts c JOIN counts a ON a.scope=c.scope AND a.player_id IS c.player_id
 AND a.team_id IS c.team_id AND a.start_year IS c.start_year AND a.stage IS c.stage AND a.axis='all'
LEFT JOIN raw.player p ON p.id=c.player_id LEFT JOIN raw.team t ON t.id=c.team_id
ORDER BY c.scope,c.start_year,c.stage,c.player_id,c.team_id,c.axis,c.category;
