import csv,sqlite3,hashlib,json,sys
from collections import defaultdict,Counter
from pathlib import Path
p=Path(sys.argv[1]); digest=hashlib.file_digest(p.open('rb'),'sha256').hexdigest()
assert digest=='105445b19f7ab829457b47dea49f24b97bc265eaf8aabb987da2379ba7f5c8cf'
c=sqlite3.connect(p.resolve().as_uri()+'?mode=ro',uri=True);c.row_factory=sqlite3.Row
schema={t:[r[1] for r in c.execute('pragma table_info('+t+')')] for t in ['discard_event','draw_event','player_state','player_tenpai_state','reach_event','event']}
print(schema,flush=True)
flag=next((x for x in ['is_tsumogiri','tsumogiri','is_tsumo_giri'] if x in schema['discard_event']),None)
assert flag,schema
c.executescript("""CREATE TEMP TABLE rr AS
SELECT r.event_id reach_event_id,r.actor_player_id player_id,e.kyoku_id,e.event_order reach_order,d.event_id declaration_event_id,de.event_order declaration_order
FROM reach_event r JOIN event e ON e.id=r.event_id
JOIN discard_event d ON d.actor_player_id=r.actor_player_id AND d.is_reach_declaration=1
JOIN event de ON de.id=d.event_id AND de.kyoku_id=e.kyoku_id AND de.event_order>e.event_order
WHERE r.is_accepted=1;
CREATE UNIQUE INDEX rr_key ON rr(kyoku_id,player_id);
CREATE UNIQUE INDEX rr_id ON rr(reach_event_id);""")
assert c.execute('select count(*) from rr').fetchone()[0]==22382
rows=[dict(r) for r in c.execute(f"""SELECT rr.*,d.{flag} mogiri,d.tile declaration_tile,ps.turn_number,ps.shanten_count,
pts.waiting_tiles,pts.waiting_type,pts.available_tile_count
FROM rr JOIN discard_event d ON d.event_id=rr.declaration_event_id
JOIN player_state ps ON ps.event_id=d.event_id AND ps.player_id=rr.player_id
JOIN player_tenpai_state pts ON pts.event_id=d.event_id AND pts.player_id=rr.player_id""")]
assert len(rows)==22382 and all(r['mogiri'] in (0,1) and r['shanten_count']==0 for r in rows)
# Retrieve own draw/discard history until declaration, for prior draw and post-discard tenpai continuity.
history=defaultdict(list)
for x in c.execute("""SELECT rr.reach_event_id,e.id event_id,e.event_order,e.type,d.tile,ps.shanten_count,ps.turn_number
FROM discard_event d JOIN event e ON e.id=d.event_id JOIN rr ON rr.kyoku_id=e.kyoku_id AND rr.player_id=d.actor_player_id AND e.event_order<=rr.declaration_order
LEFT JOIN player_state ps ON ps.event_id=e.id AND ps.player_id=rr.player_id
UNION ALL
SELECT rr.reach_event_id,e.id,e.event_order,e.type,d.tile,ps.shanten_count,ps.turn_number
FROM draw_event d JOIN event e ON e.id=d.event_id JOIN rr ON rr.kyoku_id=e.kyoku_id AND rr.player_id=d.actor_player_id AND e.event_order<rr.declaration_order
LEFT JOIN player_state ps ON ps.event_id=e.id AND ps.player_id=rr.player_id
ORDER BY reach_event_id,event_order"""):
 history[x['reach_event_id']].append(dict(x))
for r in rows:
 h=history[r['reach_event_id']];assert h[-1]['event_id']==r['declaration_event_id']
 ds=[x for x in h[:-1] if x['type']=='draw'];last=ds[-1] if ds else None
 r['last_draw_event_id']=last['event_id'] if last else None
 r['last_draw_tile']=last['tile'] if last else None
 r['last_draw_order']=last['event_order'] if last else None
 if r['mogiri']:assert last and last['tile']==r['declaration_tile'],r
 pre=[x for x in h[:-1] if x['type']=='discard']
 r['prior_discard_count']=len(pre)
 r['prior_discard_tenpai']=int(pre[-1]['shanten_count']==0) if pre and pre[-1]['shanten_count'] is not None else None
 r['prior_discard_missing_states']=sum(x['shanten_count'] is None for x in pre)
 # Count consecutive earlier own post-discard tenpai states, NOT inferred uninterrupted tenpai.
 n=0
 for x in reversed(pre):
  if x['shanten_count']!=0:break
  n+=1
 r['consecutive_prior_tenpai_discards']=n
 r['first_tenpai_discard_order']=next((x['event_order'] for x in pre if x['shanten_count']==0),None)
 r['first_tenpai_discard_turn']=next((x['turn_number'] for x in pre if x['shanten_count']==0),None)
assert sum(r['mogiri'] for r in rows)==c.execute(f'SELECT SUM(d.{flag}) FROM rr JOIN discard_event d ON d.event_id=rr.declaration_event_id').fetchone()[0]
out=Path('results/mogiri');out.mkdir(parents=True,exist_ok=True)
with (out/'declaration_detail.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
v=dict(db_sha256=digest,rows=len(rows),mogiri=sum(r['mogiri'] for r in rows),flag=flag,schema=schema,missing_prior_states=sum(r['prior_discard_missing_states'] for r in rows),checks={'unique_reach':True,'valid_flag':True,'tenpai_at_declaration':True,'mogiri_matches_draw_tile':True,'independent_sql_count':True},limitations=['Actual discard flag is authoritative; equality of draw/discard tile does not identify hand discard.','Prior tenpai observations are own post-discard states only; no assertion of continuous tenpai or subjective intent.'])
(out/'validation.json').write_text(json.dumps(v,ensure_ascii=False,indent=2));print(v,flush=True)
