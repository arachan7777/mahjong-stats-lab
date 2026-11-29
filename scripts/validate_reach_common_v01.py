import csv, hashlib, json, sqlite3, sys
from pathlib import Path
db=Path(sys.argv[1])
expected='105445b19f7ab829457b47dea49f24b97bc265eaf8aabb987da2379ba7f5c8cf'
with db.open('rb') as f: digest=hashlib.file_digest(f,'sha256').hexdigest()
assert digest==expected, (digest,expected)
con=sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True)
con.row_factory=sqlite3.Row
con.execute('PRAGMA query_only=ON')
out=Path('results/reach01');out.mkdir(parents=True,exist_ok=True)
def scalar(q): return con.execute(q).fetchone()[0]
counts={t:scalar('SELECT COUNT(*) FROM '+t) for t in ('game','kyoku','event','kyoku_player_result')}
assert counts=={'game':2084,'kyoku':25437,'event':2779703,'kyoku_player_result':101748},counts
sql=Path('sql/reach_common_detail_v01.sql').read_text()
rows=[dict(x) for x in con.execute(sql)]
n=scalar('SELECT COUNT(*) FROM reach_event WHERE is_accepted=1')
keys={r['reach_event_id'] for r in rows}
rawkeys={r[0] for r in con.execute('SELECT event_id FROM reach_event WHERE is_accepted=1')}
checks={'count':len(rows)==n,'unique':len(keys)==n,'exact_keys':keys==rawkeys,
'one_per_player_kyoku':len({(r['kyoku_id'],r['player_id']) for r in rows})==n,
'declaration':all(r['declaration_matches']==1 and r['declaration_order']>r['reach_order'] for r in rows),
'state':all(r['is_actor']==1 and r['waiting_tiles'] and r['hand'] is not None and r['team_id'] is not None and r['end_score'] is not None for r in rows),
'position':all(1<=r['reach_position']<=r['reach_count_in_kyoku']<=4 for r in rows),
'physical':all(r['physical_remaining'] is not None and 0<=r['physical_remaining']<=r['ideal_tile_count'] for r in rows),
'outcome':all(r['own_win'] in (0,1) and r['draw_count'] in (0,1) and (r['own_win']+int(r['other_win_count']>0)+r['draw_count']>=1) and (not r['draw_count'] or (r['own_win']==0 and r['other_win_count']==0)) for r in rows),
'junkara_no_tsumo':all(not r['own_tsumo'] for r in rows if r['physical_remaining']==0),
'matrix_present':all(r['matrix_rows']>0 for r in rows)}
# 独立照合: 既存成就率と同じ成立イベント以降の本人和了集合
reference={(x[0],x[1]) for x in con.execute("""SELECT r.event_id,w.type FROM reach_event r JOIN event e ON e.id=r.event_id JOIN event w ON w.kyoku_id=e.kyoku_id AND w.event_order>e.event_order JOIN agari_event a ON a.event_id=w.id AND a.actor_player_id=r.actor_player_id WHERE r.is_accepted=1 AND w.type IN ('ron','tsumo')""")}
actual={(r['reach_event_id'],kind) for r in rows for kind in ('ron','tsumo') if r['own_'+kind]}
checks['existing_fulfillment']=reference==actual
report={'db_sha256':digest,'counts':counts,'accepted_reaches':n,'rows':len(rows),'checks':checks,
'fulfilled':sum(r['own_win'] for r in rows),'ron':sum(r['own_ron'] for r in rows),'tsumo':sum(r['own_tsumo'] for r in rows),
'physical_zero':sum(r['physical_remaining']==0 for r in rows),'physical_one':sum(r['physical_remaining']==1 for r in rows),
'waiting_types':sorted({str(r['waiting_type']) for r in rows}),
'limitations':['visible remaining not yet reconstructed','possible yaku union only; per-wait role evidence not yet exported','kyoku net uses previous kyoku score or initial 25000; independent score reconciliation pending']}
(out/'validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(report,ensure_ascii=False,indent=2),flush=True)
with (out/'reach_common_detail.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
assert all(checks.values()),checks
