import sqlite3,sys,json,hashlib
from pathlib import Path
from collections import Counter
p=Path(sys.argv[1]); assert hashlib.file_digest(p.open('rb'),'sha256').hexdigest()=='105445b19f7ab829457b47dea49f24b97bc265eaf8aabb987da2379ba7f5c8cf'
c=sqlite3.connect(p.resolve().as_uri()+'?mode=ro',uri=True);c.row_factory=sqlite3.Row
ids=[7648,33801,655802,1516435,1681967,1706378,2025837,2573300,2614400]
out=[]
for i in ids:
 r=dict(c.execute("""select e.kyoku_id,e.event_order,r.actor_player_id,d.event_id declaration_event_id,de.event_order declaration_order,d.tile,d.is_tsumogiri,r.is_accepted,p.name player_name from reach_event r join event e on e.id=r.event_id join discard_event d on d.actor_player_id=r.actor_player_id and d.is_reach_declaration=1 join event de on de.id=d.event_id and de.kyoku_id=e.kyoku_id and de.event_order>e.event_order join player p on p.id=r.actor_player_id where r.event_id=?""",(i,)).fetchone())
 pid=r['actor_player_id'];k=r['kyoku_id']
 assert r['is_accepted']==r['is_tsumogiri']==1
 ev=[]
 for e in c.execute('select * from event where kyoku_id=? and event_order<=? order by event_order',(k,r['declaration_order'])):
  x=dict(e)
  x['state']=[dict(a) for a in c.execute('select * from player_state where event_id=? and player_id=?',(e['id'],pid))]
  x['tenpai']=[dict(a) for a in c.execute('select * from player_tenpai_state where event_id=? and player_id=?',(e['id'],pid))]
  for t in ('draw_event','discard_event','ankan_event','pon_event','chi_event','reach_event'):
   if c.execute("select 1 from sqlite_master where type='table' and name=?",(t,)).fetchone():
    a=[dict(a) for a in c.execute('select * from '+t+' where event_id=?',(e['id'],))]
    if a:x[t]=a
  ev.append(x)
 haipai=[e for e in ev if e['type']=='haipai' and e['state']]
 draws=[(e,a) for e in ev for a in e.get('draw_event',[]) if a['actor_player_id']==pid]
 discards=[(e,a) for e in ev for a in e.get('discard_event',[]) if a['actor_player_id']==pid]
 assert len(discards)==1 and discards[0][0]['id']==r['declaration_event_id']
 assert draws and draws[-1][1]['tile']==r['tile']
 own_ankan=[a for e in ev for a in e.get('ankan_event',[]) if a['actor_player_id']==pid]
 all_calls=[e['type'] for e in ev if e['type'] in ('chi','pon','ankan','kakan','daiminkan')]
 yaku=[dict(a) for a in c.execute("""select n.name,a.han from agari_yaku a join yaku_name n on n.id=a.yaku_name_id join agari_event ag on ag.event_id=a.agari_event_id join event e on e.id=ag.event_id where e.kyoku_id=? and ag.actor_player_id=?""",(k,pid))]
 item=dict(reach_event_id=i,**r,haipai=haipai,own_draws=[dict(event_id=e['id'],**{key:v for key,v in a.items() if key!='event_id'}) for e,a in draws],own_ankan=own_ankan,all_calls=all_calls,yaku=yaku,events=ev)
 out.append(item)
 print(json.dumps({key:item[key] for key in ('reach_event_id','player_name','kyoku_id','tile','haipai','own_draws','own_ankan','all_calls','yaku')},ensure_ascii=False),flush=True)
o=Path('results/mogiri-first');o.mkdir(parents=True,exist_ok=True)
(o/'first9.json').write_text(json.dumps(out,ensure_ascii=False,indent=2))
