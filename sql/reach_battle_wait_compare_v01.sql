-- SQL04: directional pair comparison at the later declaration discard.
-- Main denominator: each unordered pair once, two directional observations.
-- Re-observations when another player joins are retained in separate detail.
WITH scopes(scope) AS (VALUES ('all'),('player'),('team'),('season'),('stage'),('season_stage'),('player_season'),('player_stage'),('player_season_stage'),('team_season'),('team_stage'),('team_season_stage')),
b AS (
 SELECT s.scope,CASE WHEN s.scope LIKE 'player%' THEN p.player_id END player_id,
 CASE WHEN s.scope LIKE 'team%' THEN p.team_id END team_id,
 CASE WHEN instr(s.scope,'season')>0 THEN p.start_year END start_year,
 CASE WHEN instr(s.scope,'stage')>0 THEN p.stage END stage,
 p.*
 FROM battle_pairs p CROSS JOIN scopes s WHERE p.new_pair=1
),
expanded AS (
 SELECT scope,player_id,team_id,start_year,stage,'visible' axis,visible_class class,own_win,own_ron,own_tsumo,deal_in,draw FROM b WHERE applicable=1
 UNION ALL SELECT scope,player_id,team_id,start_year,stage,'physical',physical_class,own_win,own_ron,own_tsumo,deal_in,draw FROM b WHERE applicable=1
 UNION ALL SELECT scope,player_id,team_id,start_year,stage,'unseen_wall',unseen_class,own_win,own_ron,own_tsumo,deal_in,draw FROM b WHERE applicable=1
 UNION ALL SELECT scope,player_id,team_id,start_year,stage,'combined',visible_class||'_'||physical_class,own_win,own_ron,own_tsumo,deal_in,draw FROM b WHERE applicable=1
),
counts AS (
 SELECT scope,player_id,team_id,start_year,stage,axis,class,COUNT(*) pair_count,
 SUM(own_win) win_count,SUM(own_ron) ron_count,SUM(own_tsumo) tsumo_count,SUM(deal_in) deal_in_count,SUM(draw) draw_count
 FROM expanded GROUP BY scope,player_id,team_id,start_year,stage,axis,class
)
SELECT c.*,p.name player_name,t.name team_name,
 100.0*win_count/NULLIF(pair_count,0) fulfillment_pct,
 100.0*ron_count/NULLIF(pair_count,0) ron_pct,100.0*tsumo_count/NULLIF(pair_count,0) tsumo_pct,
 100.0*deal_in_count/NULLIF(pair_count,0) deal_in_pct,100.0*draw_count/NULLIF(pair_count,0) draw_pct
FROM counts c LEFT JOIN raw.player p ON p.id=c.player_id LEFT JOIN raw.team t ON t.id=c.team_id
ORDER BY scope,start_year,stage,player_id,team_id,axis,class;
