-- 共通判定原典v1.0（2026-11-30）：山残存＝available_tile_count、公開表示牌除外。
-- SQL07: 純ガラクタリーチ暫定研究分類。先制・愚形4種・見た目残数1以上。
-- 打点条件なし。心理状態を推測せず成立行為を操作的定義とする。
WITH scopes(scope) AS (
 VALUES ('all'),('player'),('team'),('season'),('stage'),('season_stage'),
 ('player_season'),('player_stage'),('player_season_stage'),
 ('team_season'),('team_stage'),('team_season_stage')
),
categories(category) AS (
 VALUES ('all'),('first'),('first_bad'),('pure'),('pure_zero'),('pure_one'),('pure_two_plus'),('pure_riichi_only'),('pure_garakuta'),('pure_super_garakuta'),('pure_tanki'),('pure_shanpon'),('pure_kanchan'),('pure_penchan'),('pure_visible_one'),('pure_visible_two'),('pure_visible_three'),('pure_visible_four_plus'),('pure_multi'),('unresolved')
),
base AS MATERIALIZED (
 SELECT s.scope,
 CASE WHEN s.scope LIKE 'player%' THEN r.player_id END AS player_id,
 CASE WHEN s.scope LIKE 'team%' THEN r.team_id END AS team_id,
 CASE WHEN INSTR(s.scope,'season')>0 THEN r.start_year END AS start_year,
 CASE WHEN INSTR(s.scope,'stage')>0 THEN r.stage END AS stage,
 r.visible_remaining AS n,r.riichi_only AS only_reach,r.applicable,
 r.wall_remaining AS wall,r.reach_position AS pos,r.reach_count_in_kyoku AS nr,r.waiting_type AS shape,
 CASE WHEN r.applicable=1 AND r.reach_position=1 AND r.visible_remaining>=1 AND r.waiting_type IN ('単騎','シャンポン','カンチャン','ペンチャン') THEN 1 ELSE 0 END AS pure,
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
 OR (c.category='first' AND pos=1)
 OR (c.category='first_bad' AND pos=1 AND shape IN ('単騎','シャンポン','カンチャン','ペンチャン'))
 OR (c.category='unresolved' AND applicable=0)
 OR (pure=1 AND (c.category='pure'
 OR (c.category='pure_zero' AND wall=0)
 OR (c.category='pure_one' AND wall=1)
 OR (c.category='pure_two_plus' AND wall>=2)
 OR (c.category='pure_riichi_only' AND only_reach=1)
 OR (c.category='pure_garakuta' AND n<=3 AND only_reach=1)
 OR (c.category='pure_super_garakuta' AND n<=2 AND only_reach=1)
 OR (c.category='pure_tanki' AND shape='単騎')
 OR (c.category='pure_shanpon' AND shape='シャンポン')
 OR (c.category='pure_kanchan' AND shape='カンチャン')
 OR (c.category='pure_penchan' AND shape='ペンチャン')
 OR (c.category='pure_visible_one' AND n=1)
 OR (c.category='pure_visible_two' AND n=2)
 OR (c.category='pure_visible_three' AND n=3)
 OR (c.category='pure_visible_four_plus' AND n>=4)
 OR (c.category='pure_multi' AND nr>=2)))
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
