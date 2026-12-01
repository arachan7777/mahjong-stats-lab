import csv,sqlite3,hashlib,json,sys
from collections import defaultdict,Counter
from pathlib import Path
p=Path(sys.argv[1]); digest=hashlib.file_digest(p.open('rb'),'sha256').hexdigest()
assert digest=='105445b19f7ab829457b47dea49f24b97bc265eaf8aabb987da2379ba7f5c8cf'
c=sqlite3.connect(p.resolve().as_uri()+'?mode=ro',uri=True);c.row_factory=sqlite3.Row
c.executescript("""CREATE TEMP TABLE rr AS
SELECT r.event_id reach_event_id,r.actor_player_id player_id,e.kyoku_id,e.event_order reach_order,d.event_id declaration_event_id,de.event_order declaration_order,d.is_tsumogiri mogiri
FROM reach_event r JOIN event e ON e.id=r.event_id
JOIN discard_event d ON d.actor_player_id=r.actor_player_id AND d.is_reach_declaration=1
JOIN event de ON de.id=d.event_id AND de.kyoku_id=e.kyoku_id AND de.event_order>e.event_order
WHERE r.is_accepted=1;
CREATE UNIQUE INDEX rr_key ON rr(kyoku_id,player_id);
CREATE UNIQUE INDEX rr_id ON rr(reach_event_id);""")
assert tuple(c.execute('select count(*),sum(mogiri) from rr').fetchone())==(22382,585)
rs=[dict(r) for r in c.execute('SELECT * FROM rr WHERE mogiri=1 ORDER BY reach_event_id')]
opp=defaultdict(list)
for x in c.execute('SELECT m.reach_event_id,r.player_id,r.reach_event_id opponent_reach_id,r.declaration_event_id,r.declaration_order FROM rr m JOIN rr r ON r.kyoku_id=m.kyoku_id AND r.player_id<>m.player_id AND r.declaration_order<m.declaration_order WHERE m.mogiri=1 ORDER BY m.reach_event_id,r.declaration_order'):
 opp[x['reach_event_id']].append(dict(x))
hist=defaultdict(list)
for x in c.execute("""SELECT rr.reach_event_id,e.id event_id,e.event_order,e.type,d.tile,ps.shanten_count,ps.turn_number,pts.waiting_tiles
FROM discard_event d JOIN event e ON e.id=d.event_id JOIN rr ON rr.kyoku_id=e.kyoku_id AND rr.player_id=d.actor_player_id AND e.event_order<=rr.declaration_order
LEFT JOIN player_state ps ON ps.event_id=e.id AND ps.player_id=rr.player_id
LEFT JOIN player_tenpai_state pts ON pts.event_id=e.id AND pts.player_id=rr.player_id
WHERE rr.mogiri=1
UNION ALL
SELECT rr.reach_event_id,e.id,e.event_order,e.type,d.tile,ps.shanten_count,ps.turn_number,pts.waiting_tiles
FROM draw_event d JOIN event e ON e.id=d.event_id JOIN rr ON rr.kyoku_id=e.kyoku_id AND rr.player_id=d.actor_player_id AND e.event_order<rr.declaration_order
LEFT JOIN player_state ps ON ps.event_id=e.id AND ps.player_id=rr.player_id
LEFT JOIN player_tenpai_state pts ON pts.event_id=e.id AND pts.player_id=rr.player_id
WHERE rr.mogiri=1
ORDER BY reach_event_id,event_order"""):
 hist[x['reach_event_id']].append(dict(x))
out=Path('results/mogiri-timing');out.mkdir(parents=True,exist_ok=True)
def write(name,rows):
 with (out/name).open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
for r in rs:
 k=r['reach_event_id']; h=hist[k]; other=opp[k]
 assert h[-1]['event_id']==r['declaration_event_id'] and h[-1]['shanten_count']==0
 pre=[x for x in h[:-1] if x['type']=='discard']; draws=[x for x in h[:-1] if x['type']=='draw']; assert draws and draws[-1]['tile']==h[-1]['tile']
 assert all(x['shanten_count'] is not None for x in pre)
 run=[]
 for x in reversed(pre):
  if x['shanten_count']!=0:break
  run.append(x)
 run.reverse()
 fst=other[0] if other else None; lst=other[-1] if other else None
 f=fst['declaration_order'] if fst else None; l=lst['declaration_order'] if lst else None
 n=sum(x['event_order']>f for x in draws) if fst else None
 nlast=sum(x['event_order']>l for x in draws) if lst else None
 prior=pre[-1] if pre else None; first=next((x for x in pre if x['shanten_count']==0),None)
 # First opponent only, using last consecutive series of own post-discard tenpai observations.
 # If other declaration preceded that series, distinguish whether an earlier tenpai had been observed.
 if not fst: cat='first'
 elif not run: cat='prior_unconfirmed'
 elif run[0]['event_order']<f:
  cat='tenpai_before_first_opp_next_draw' if n==1 else 'tenpai_before_first_opp_later_draw' if n>1 else 'other_during_own_turn'
 else: cat='tenpai_observation_run_after_first_opp'
 r.update(other_reach_count=len(other),first_opp_reach_id=fst['opponent_reach_id'] if fst else None,first_opp_order=f,last_opp_reach_id=lst['opponent_reach_id'] if lst else None,last_opp_order=l,draws_after_first_opp=n,draws_after_last_opp=nlast,prior_discard_count=len(pre),prior_discard_order=prior['event_order'] if prior else None,prior_discard_tenpai=int(prior['shanten_count']==0) if prior else None,first_tenpai_discard_order=first['event_order'] if first else None,run_start_order=run[0]['event_order'] if run else None,run_start_turn=run[0]['turn_number'] if run else None,consecutive_prior_tenpai_discards=len(run),last_draw_order=draws[-1]['event_order'],prior_waiting_tiles=prior['waiting_tiles'] if prior else None,declaration_waiting_tiles=h[-1]['waiting_tiles'],category=cat)
 assert not fst or f<r['declaration_order']
 assert not fst or n>=1
write('timing_detail.csv',rs)
write('own_history.csv',[x for v in hist.values() for x in v])
write('opponent_declarations.csv',[x for v in opp.values() for x in v])
counts=Counter(r['category'] for r in rs)
assert sum(counts.values())==585 and counts['first']==339
assert sum(r['prior_discard_tenpai']==1 for r in rs)==555
assert sum(r['other_reach_count']>0 for r in rs)==246
v={'db_sha256':digest,'accepted':22382,'mogiri':585,'counts':dict(counts),'checks':{'unique_reach':True,'source_flag':True,'last_draw_matches':True,'prior_observation_555':True,'first_339_chase_246':True},'limitations':['Observation of own post-discard states, not continuous tenpai, no inferred intention.','Other reach order is declaration discard of accepted reaches only.','First own draw after first opponent declaration counts as next draw; latest opponent also recorded separately.']}
(out/'validation.json').write_text(json.dumps(v,ensure_ascii=False,indent=2));print(v,flush=True)
