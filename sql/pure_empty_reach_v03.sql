-- 第13指標 v0.3：共通判定原典v1.0（2026-11-30）
-- 山残存0枚（公開表ドラ・カンドラ表示牌除外）、成立リーチが分母。
-- visible_dora_only_count は履歴比較用の内数。旧v0.2の主判定は廃止。
WITH
params AS (SELECT NULL AS start_year, NULL AS stage),
selected_games AS MATERIALIZED (
 SELECT g.id AS game_id
 FROM game g
 JOIN season_stage ss ON ss.id=g.season_stage_id
 JOIN league_season ls ON ls.id=ss.league_season_id
 CROSS JOIN params cfg
 WHERE (cfg.start_year IS NULL OR ls.start_year=cfg.start_year)
   AND (cfg.stage IS NULL OR ss.stage=cfg.stage)
),
accepted_reaches AS MATERIALIZED (
 SELECT re.kyoku_id,re.id AS reach_event_id,
        re.event_order AS reach_event_order,
        r.actor_player_id AS player_id
 FROM reach_event r
 JOIN event re ON re.id=r.event_id
 JOIN kyoku k ON k.id=re.kyoku_id
 JOIN selected_games sg ON sg.game_id=k.game_id
 WHERE r.is_accepted=1
),
declaration_states AS MATERIALIZED (
 SELECT a.player_id,a.kyoku_id,a.reach_event_id,
        d.id AS declaration_event_id,
        pts.waiting_tiles,
        pts.available_tile_count,
        pts.dora_indicator_tile_count
 FROM accepted_reaches a
 JOIN discard_event de ON de.actor_player_id=a.player_id
                       AND de.is_reach_declaration=1
 JOIN event d ON d.id=de.event_id
             AND d.kyoku_id=a.kyoku_id
             AND d.event_order>a.reach_event_order
 JOIN player_tenpai_state pts ON pts.event_id=d.id
                            AND pts.player_id=a.player_id
                            AND pts.is_actor=1
),
by_player AS (
 SELECT player_id,COUNT(*) AS accepted_reach_count,
        SUM(CASE WHEN available_tile_count=0
                 THEN 1 ELSE 0 END) AS pure_empty_reach_count,
        SUM(CASE WHEN available_tile_count=0 THEN 1 ELSE 0 END)
           AS zero_excluding_visible_dora_count,
        SUM(CASE WHEN available_tile_count=0 AND dora_indicator_tile_count>0
                 THEN 1 ELSE 0 END) AS visible_dora_only_count
 FROM declaration_states
 GROUP BY player_id
)
SELECT p.id AS player_id,p.name AS player_name,
       b.accepted_reach_count,b.pure_empty_reach_count,
       ROUND(100.0*b.pure_empty_reach_count/
             NULLIF(b.accepted_reach_count,0),4)
             AS pure_empty_reach_pct,
       b.zero_excluding_visible_dora_count,
       b.visible_dora_only_count
FROM by_player b
JOIN player p ON p.id=b.player_id
ORDER BY pure_empty_reach_pct DESC,
         b.pure_empty_reach_count DESC,
         b.accepted_reach_count DESC,p.name;
