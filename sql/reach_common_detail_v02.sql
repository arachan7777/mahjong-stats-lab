-- 共通判定原典v1.0（2026-11-30）：山残存＝available_tile_count、公開表示牌除外。
-- リーチ徹底研究 SQL01 v0.2: 成立リーチ全件の直接抽出（分類前の基礎明細）
-- 正本DBは読み取り専用。見た目残存枚数の確定は独立再構成で照合する。
WITH
r AS MATERIALIZED (
 SELECT re.event_id AS reach_event_id,re.actor_player_id AS player_id,
        e.kyoku_id,e.event_order AS reach_order,
        ROW_NUMBER() OVER(PARTITION BY e.kyoku_id ORDER BY e.event_order,e.id) AS reach_position,
        COUNT(*) OVER(PARTITION BY e.kyoku_id) AS reach_count_in_kyoku
 FROM reach_event re JOIN event e ON e.id=re.event_id WHERE re.is_accepted=1
),
d AS MATERIALIZED (
 SELECT r.reach_event_id,COUNT(*) AS declaration_matches,MIN(e.id) AS declaration_event_id
 FROM r JOIN event e ON e.kyoku_id=r.kyoku_id AND e.event_order>r.reach_order AND e.type='discard'
 JOIN discard_event de ON de.event_id=e.id AND de.actor_player_id=r.player_id AND de.is_reach_declaration=1
 GROUP BY r.reach_event_id
),
scores AS MATERIALIZED (
 SELECT kpr.kyoku_id,kpr.player_id,kpr.player_wind,kpr.score AS end_score,
        LAG(kpr.score,1,25000) OVER(PARTITION BY k.game_id,kpr.player_id ORDER BY k.round,k.honba_count,k.id) AS start_score
 FROM kyoku_player_result kpr JOIN kyoku k ON k.id=kpr.kyoku_id
),
wins AS MATERIALIZED (
 SELECT r.reach_event_id,
 SUM(CASE WHEN e.type='ron' AND a.actor_player_id=r.player_id THEN 1 ELSE 0 END) AS own_ron,
 SUM(CASE WHEN e.type='tsumo' AND a.actor_player_id=r.player_id THEN 1 ELSE 0 END) AS own_tsumo,
 SUM(CASE WHEN e.type='ron' AND a.target_player_id=r.player_id THEN 1 ELSE 0 END) AS deal_in_count,
 SUM(CASE WHEN a.actor_player_id<>r.player_id THEN 1 ELSE 0 END) AS other_win_count,
 SUM(CASE WHEN e.type='ryukyoku' THEN 1 ELSE 0 END) AS draw_count,
 SUM(CASE WHEN a.actor_player_id=r.player_id THEN a.agari_points END) AS own_agari_points
 FROM r LEFT JOIN event e ON e.kyoku_id=r.kyoku_id AND e.event_order>r.reach_order AND e.type IN ('ron','tsumo','ryukyoku')
 LEFT JOIN agari_event a ON a.event_id=e.id GROUP BY r.reach_event_id
),
roles AS MATERIALIZED (
 SELECT d.reach_event_id,COUNT(DISTINCT m.id) AS matrix_rows,
 COUNT(DISTINCT m.waiting_tile) AS matrix_wait_types,
 GROUP_CONCAT(DISTINCT y.name) AS possible_yaku
 FROM d JOIN r ON r.reach_event_id=d.reach_event_id
 LEFT JOIN tenpai_agari_matrix m ON m.event_id=d.declaration_event_id AND m.player_id=r.player_id
 LEFT JOIN tenpai_yaku ty ON ty.tenpai_agari_matrix_id=m.id
 LEFT JOIN yaku_name y ON y.id=ty.yaku_name_id
 GROUP BY d.reach_event_id
)
SELECT r.*,k.game_id,k.round,k.honba_count,ls.start_year,ss.stage,
       p.name AS player_name,gpr.team_id,t.name AS team_name,s.player_wind,
       d.declaration_matches,d.declaration_event_id,e.event_order AS declaration_order,
       de.tile AS declaration_tile,ps.turn_number,ps.hand,ps.called_blocks,
       pts.is_actor,pts.is_reached,pts.is_furiten,pts.waiting_tiles,pts.waiting_type,
       pts.tile_type_count,pts.ideal_tile_count,pts.discarded_tile_count,
       pts.available_tile_count,pts.dora_indicator_tile_count,
       pts.available_tile_count AS wall_remaining,
       pts.available_tile_count+pts.dora_indicator_tile_count AS physical_remaining_reference,
       roles.matrix_rows,roles.matrix_wait_types,roles.possible_yaku,
       w.own_ron,w.own_tsumo,w.own_ron+w.own_tsumo AS own_win,
       w.deal_in_count,w.other_win_count,w.draw_count,w.own_agari_points,
       s.start_score,s.end_score,s.end_score-s.start_score AS kyoku_net_points
FROM r JOIN kyoku k ON k.id=r.kyoku_id JOIN game g ON g.id=k.game_id
JOIN season_stage ss ON ss.id=g.season_stage_id JOIN league_season ls ON ls.id=ss.league_season_id
LEFT JOIN player p ON p.id=r.player_id
LEFT JOIN game_player_result gpr ON gpr.game_id=k.game_id AND gpr.player_id=r.player_id
LEFT JOIN team t ON t.id=gpr.team_id
LEFT JOIN scores s ON s.kyoku_id=r.kyoku_id AND s.player_id=r.player_id
LEFT JOIN d ON d.reach_event_id=r.reach_event_id
LEFT JOIN event e ON e.id=d.declaration_event_id
LEFT JOIN discard_event de ON de.event_id=e.id
LEFT JOIN player_state ps ON ps.event_id=e.id AND ps.player_id=r.player_id
LEFT JOIN player_tenpai_state pts ON pts.event_id=e.id AND pts.player_id=r.player_id AND pts.is_actor=1
LEFT JOIN roles ON roles.reach_event_id=r.reach_event_id
LEFT JOIN wins w ON w.reach_event_id=r.reach_event_id
ORDER BY r.kyoku_id,r.reach_order,r.reach_event_id;
