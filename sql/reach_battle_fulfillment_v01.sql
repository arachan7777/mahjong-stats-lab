-- リーチ徹底研究 SQL03 v0.1: めくり合い成就率
-- SQL01の成立リーチ明細を再利用。最終成立人数で排他的分類。
-- 一人一局一件。対他家別枚数比較はSQL04の対象。
WITH scopes(scope) AS (
 VALUES ('all'),('player'),('team'),('season'),('stage'),('season_stage'),
 ('player_season'),('player_stage'),('player_season_stage'),
 ('team_season'),('team_stage'),('team_season_stage')
),
categories(category) AS (
 VALUES ('all'),('single'),('two'),('three'),('four'),('multi'),
 ('multi_first'),('multi_chase'),('multi_pos2'),('multi_pos3'),('multi_pos4')
),
base AS MATERIALIZED (
 SELECT s.scope,
 CASE WHEN s.scope LIKE 'player%' THEN r.player_id END AS player_id,
 CASE WHEN s.scope LIKE 'team%' THEN r.team_id END AS team_id,
 CASE WHEN INSTR(s.scope,'season')>0 THEN r.start_year END AS start_year,
 CASE WHEN INSTR(s.scope,'stage')>0 THEN r.stage END AS stage,
 r.reach_count_in_kyoku AS n,r.reach_position AS pos,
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
 WHERE c.category='all'
 OR (c.category='single' AND n=1) OR (c.category='two' AND n=2)
 OR (c.category='three' AND n=3) OR (c.category='four' AND n=4)
 OR (c.category='multi' AND n>=2)
 OR (c.category='multi_first' AND n>=2 AND pos=1)
 OR (c.category='multi_chase' AND n>=2 AND pos>1)
 OR (c.category='multi_pos2' AND pos=2)
 OR (c.category='multi_pos3' AND pos=3)
 OR (c.category='multi_pos4' AND pos=4)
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
