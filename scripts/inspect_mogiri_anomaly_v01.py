import sqlite3,sys,json,hashlib
from pathlib import Path
p=Path(sys.argv[1]); assert hashlib.file_digest(p.open('rb'),'sha256').hexdigest()=='105445b19f7ab829457b47dea49f24b97bc265eaf8aabb987da2379ba7f5c8cf'
c=sqlite3.connect(p.resolve().as_uri()+'?mode=ro',uri=True);c.row_factory=sqlite3.Row
ids=[6275,61938,314339,394025,609361,861526,912097,993500,1057076,1065254,1179537,1234761,1739820,2032806,2105888,2137949,2419367,2427309,2597836,2635066,2718827]
tables=[r[0] for r in c.execute("select name from sqlite_master where type='table'")]
schemas={t:[r[1] for r in c.execute('pragma table_info('+t+')')] for t in tables}
eventtables=[t for t,cols in schemas.items() if 'event_id' in cols and t not in ('player_state','player_tenpai_state','tenpai_agari_matrix')]
out=[]
for i in ids:
 r=dict(c.execute("""select e.kyoku_id,e.event_order,r.actor_player_id,d.event_id declaration_event_id,de.event_order declaration_order from reach_event r join event e on e.id=r.event_id join discard_event d on d.actor_player_id=r.actor_player_id and d.is_reach_declaration=1 join event de on de.id=d.event_id and de.kyoku_id=e.kyoku_id and de.event_order>e.event_order where r.event_id=?""",(i,)).fetchone())
 prior=c.execute("""select max(e.event_order) from discard_event d join event e on e.id=d.event_id where e.kyoku_id=? and d.actor_player_id=? and e.event_order<?""",(r['kyoku_id'],r['actor_player_id'],r['event_order'])).fetchone()[0]
 ev=[]
 for e in c.execute('select * from event where kyoku_id=? and event_order between ? and ? order by event_order',(r['kyoku_id'],prior,r['declaration_order'])):
  x=dict(e);x['detail']={}
  for t in eventtables:
   a=[dict(a) for a in c.execute('select * from '+t+' where event_id=?',(e['id'],))]
   if a:x['detail'][t]=a
  ev.append(x)
 out.append(dict(reach_event_id=i,**r,events=ev))
o=Path('results/mogiri-anomaly');o.mkdir(parents=True,exist_ok=True)
(o/'events.json').write_text(json.dumps({'schemas':schemas,'cases':out},ensure_ascii=False,indent=2))
for r in out:print(r['reach_event_id'],[(e['type'],{t:[{k:v for k,v in x.items() if k in ('actor_player_id','tile','is_tsumogiri','meld_type','type')} for x in a] for t,a in e['detail'].items()}) for e in r['events']],flush=True)
