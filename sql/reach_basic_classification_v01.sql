-- リーチ徹底研究 SQL02 v0.1: 基本分類・成就率
-- reach_detail は検証済みSQL01明細の必要列のみを取り込んだ一時表。
-- raw は固定版正本を読み取り専用で接続したスキーマ。
WITH participation AS MATERIALIZED (
 SELECT kpr.kyoku_id,kpr.player_id,gpr.team_id,ls.start_year,ss.stage,
        COALESCE(r.reach_position,0) AS reach_position,
        COALESCE(r.own_win,0) AS own_win,COALESCE(r.own_ron,0) AS own_ron,
        COALESCE(r.own_tsumo,0) AS own_tsumo
 FROM raw.kyoku_player_result kpr
 JOIN raw.kyoku k ON k.id=kpr.kyoku_id
 JOIN raw.game g ON g.id=k.game_id
 JOIN raw.season_stage ss ON ss.id=g.season_stage_id
 JOIN raw.league_season ls ON ls.id=ss.league_season_id
 JOIN raw.game_player_result gpr ON gpr.game_id=k.game_id AND gpr.player_id=kpr.player_id
 LEFT JOIN reach_detail r ON r.kyoku_id=kpr.kyoku_id AND r.player_id=kpr.player_id
),
scopes AS (
 SELECT 'all' AS scope,NULL AS player_id,NULL AS team_id,NULL AS start_year,NULL AS stage
 UNION ALL SELECT 'player',NULL,NULL,NULL,NULL
 UNION ALL SELECT 'team',NULL,NULL,NULL,NULL
 UNION ALL SELECT 'season',NULL,NULL,NULL,NULL
 UNION ALL SELECT 'stage',NULL,NULL,NULL,NULL
 UNION ALL SELECT 'season_stage',NULL,NULL,NULL,NULL
 UNION ALL SELECT 'player_season',NULL,NULL,NULL,NULL
 UNION ALL SELECT 'player_stage',NULL,NULL,NULL,NULL
 UNION ALL SELECT 'player_season_stage',NULL,NULL,NULL,NULL
 UNION ALL SELECT 'team_season',NULL,NULL,NULL,NULL
 UNION ALL SELECT 'team_stage',NULL,NULL,NULL,NULL
 UNION ALL SELECT 'team_season_stage',NULL,NULL,NULL,NULL
),
base AS (
 SELECT s.scope,
 CASE WHEN s.scope LIKE 'player%' THEN p.player_id END AS player_id,
 CASE WHEN s.scope LIKE 'team%' THEN p.team_id END AS team_id,
 CASE WHEN INSTR(s.scope,'season')>0 THEN p.start_year END AS start_year,
 CASE WHEN INSTR(s.scope,'stage')>0 THEN p.stage END AS stage,
 p.reach_position,p.own_win,p.own_ron,p.own_tsumo
 FROM participation p CROSS JOIN scopes s
),
counts AS (
 SELECT scope,player_id,team_id,start_year,stage,COUNT(*) AS played_kyoku,
 SUM(reach_position>0) AS reach_count,SUM(reach_position=1) AS first_count,
 SUM(reach_position>1) AS chase_count,SUM(own_win) AS win_count,
 SUM(own_ron) AS ron_count,SUM(own_tsumo) AS tsumo_count,
 SUM(CASE WHEN reach_position=1 THEN own_win ELSE 0 END) AS first_win,
 SUM(CASE WHEN reach_position>1 THEN own_win ELSE 0 END) AS chase_win,
 SUM(CASE WHEN reach_position=1 THEN own_ron ELSE 0 END) AS first_ron,
 SUM(CASE WHEN reach_position=1 THEN own_tsumo ELSE 0 END) AS first_tsumo,
 SUM(CASE WHEN reach_position>1 THEN own_ron ELSE 0 END) AS chase_ron,
 SUM(CASE WHEN reach_position>1 THEN own_tsumo ELSE 0 END) AS chase_tsumo
 FROM base GROUP BY scope,player_id,team_id,start_year,stage
)
SELECT c.*,p.name AS player_name,t.name AS team_name,
 100.0*reach_count/NULLIF(played_kyoku,0) AS reach_pct,
 100.0*first_count/NULLIF(reach_count,0) AS first_pct,
 100.0*chase_count/NULLIF(reach_count,0) AS chase_pct,
 100.0*first_count/NULLIF(played_kyoku,0) AS first_per_kyoku_pct,
 100.0*chase_count/NULLIF(played_kyoku,0) AS chase_per_kyoku_pct,
 100.0*win_count/NULLIF(reach_count,0) AS fulfillment_pct,
 100.0*ron_count/NULLIF(reach_count,0) AS ron_pct,
 100.0*tsumo_count/NULLIF(reach_count,0) AS tsumo_pct,
 100.0*first_win/NULLIF(first_count,0) AS first_fulfillment_pct,
 100.0*chase_win/NULLIF(chase_count,0) AS chase_fulfillment_pct,
 100.0*first_ron/NULLIF(first_count,0) AS first_ron_pct,
 100.0*first_tsumo/NULLIF(first_count,0) AS first_tsumo_pct,
 100.0*chase_ron/NULLIF(chase_count,0) AS chase_ron_pct,
 100.0*chase_tsumo/NULLIF(chase_count,0) AS chase_tsumo_pct
FROM counts c LEFT JOIN raw.player p ON p.id=c.player_id LEFT JOIN raw.team t ON t.id=c.team_id
ORDER BY scope,start_year,stage,player_id,team_id;
