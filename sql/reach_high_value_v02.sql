-- 共通判定原典v1.0（2026-11-30）：山残存＝available_tile_count、公開表示牌除外。
-- SQL09: 全合法和了パターンの最低打点で満貫確定を判定。
-- 確定打点区分は排他的。複合条件は独立。
WITH scopes(scope) AS (
 VALUES ('all'),('player'),('team'),('season'),('stage'),('season_stage'),
 ('player_season'),('player_stage'),('player_season_stage'),
 ('team_season'),('team_stage'),('team_season_stage')
),
categories(category) AS (
 VALUES ('all'),('high'),('not_high'),('mangan'),('haneman'),('baiman'),('sanbaiman'),('yakuman_plus'),('high_first'),('high_chase'),('high_multi'),('high_zero'),('high_one'),('high_two_plus')
),
base AS MATERIALIZED (
 SELECT s.scope,
 CASE WHEN s.scope LIKE 'player%' THEN r.player_id END AS player_id,
 CASE WHEN s.scope LIKE 'team%' THEN r.team_id END AS team_id,
 CASE WHEN INSTR(s.scope,'season')>0 THEN r.start_year END AS start_year,
 CASE WHEN INSTR(s.scope,'stage')>0 THEN r.stage END AS stage,
 r.tier,r.wall_remaining AS n,r.reach_position AS pos,r.reach_count_in_kyoku AS nr,
 r.own_win,r.own_ron,r.own_tsumo,r.deal_in_count,r.other_win_count,r.draw_count,
 r.own_agari_points
 FROM reach_detail r CROSS JOIN scopes s
),
groups AS (SELECT DISTINCT scope,player_id,team_id,start_year,stage FROM base),
counts AS (
 SELECT b.scope,b.player_id,b.team_id,b.start_year,b.stage,c.category,
 COUNT(*) AS reach_count,SUM(own_win) AS win_count,SUM(own_ron) AS ron_count,
 SUM(own_tsumo) AS tsumo_count,SUM(deal_in_count>0) AS deal_in_count,
 SUM(other_win_count>0) AS other_win_count,SUM(draw_count>0) AS draw_count,
 SUM(CASE WHEN own_win=1 THEN own_agari_points ELSE 0 END) AS agari_points_sum
 FROM base b CROSS JOIN categories c
 WHERE c.category='all' OR (c.category='not_high' AND tier='not_high')
 OR (tier<>'not_high' AND (c.category='high' OR c.category=tier
 OR (c.category='high_first' AND pos=1) OR (c.category='high_chase' AND pos>1)
 OR (c.category='high_multi' AND nr>=2) OR (c.category='high_zero' AND n=0)
 OR (c.category='high_one' AND n=1) OR (c.category='high_two_plus' AND n>=2)))
 GROUP BY b.scope,b.player_id,b.team_id,b.start_year,b.stage,c.category
),
filled AS (
 SELECT g.*,c.category,COALESCE(a.reach_count,0) AS reach_count,
 COALESCE(a.win_count,0) AS win_count,COALESCE(a.ron_count,0) AS ron_count,
 COALESCE(a.tsumo_count,0) AS tsumo_count,COALESCE(a.deal_in_count,0) AS deal_in_count,
 COALESCE(a.other_win_count,0) AS other_win_count,COALESCE(a.draw_count,0) AS draw_count,
 COALESCE(a.agari_points_sum,0) AS agari_points_sum
 FROM groups g CROSS JOIN categories c LEFT JOIN counts a
 ON a.scope=g.scope AND a.player_id IS g.player_id AND a.team_id IS g.team_id
 AND a.start_year IS g.start_year AND a.stage IS g.stage AND a.category=c.category
)
SELECT f.*,p.name AS player_name,t.name AS team_name,
 100.0*f.reach_count/NULLIF(a.reach_count,0) AS occurrence_pct,
 100.0*f.win_count/NULLIF(f.reach_count,0) AS fulfillment_pct,
 100.0*f.ron_count/NULLIF(f.reach_count,0) AS ron_pct,
 100.0*f.tsumo_count/NULLIF(f.reach_count,0) AS tsumo_pct,
 100.0*f.deal_in_count/NULLIF(f.reach_count,0) AS deal_in_pct,
 100.0*f.other_win_count/NULLIF(f.reach_count,0) AS other_win_pct,
 100.0*f.draw_count/NULLIF(f.reach_count,0) AS draw_pct,
 1.0*f.agari_points_sum/NULLIF(f.win_count,0) AS avg_agari_points
FROM filled f JOIN filled a ON a.scope=f.scope AND a.player_id IS f.player_id
 AND a.team_id IS f.team_id AND a.start_year IS f.start_year AND a.stage IS f.stage AND a.category='all'
LEFT JOIN raw.player p ON p.id=f.player_id LEFT JOIN raw.team t ON t.id=f.team_id
ORDER BY f.scope,f.start_year,f.stage,f.player_id,f.team_id,f.category;
