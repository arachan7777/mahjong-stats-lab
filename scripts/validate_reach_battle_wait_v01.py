import csv,hashlib,json,sqlite3,sys,itertools
from collections import Counter,defaultdict
from pathlib import Path
from reach04_inventory import Inventory,remaining,counts,sign,require
from reach04_replay import normal,TYPES
db,src,prev=map(Path,sys.argv[1:4])
out=Path('results/reach04');out.mkdir(parents=True,exist_ok=True)
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):
 with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def write(p,rows,fields=None):
 with p.open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=fields or list(rows[0]));w.writeheader();w.writerows(rows)
def waits(s):return tuple(sorted(set(normal(t.strip()) for t in s.split(',') if t.strip())))
digest=sha(db);assert digest=='105445b19f7ab829457b47dea49f24b97bc265eaf8aabb987da2379ba7f5c8cf'
v1=json.loads((src/'validation.json').read_text());v3=json.loads((prev/'validation.json').read_text())
assert v1['db_sha256']==v3['db_sha256']==digest and all(v1['checks'].values()) and all(v3['checks'].values())
assert sha(src/'reach_common_detail.csv')==v3['source_csv_sha256']
byky=defaultdict(list)
for r in read(src/'reach_common_detail.csv'):
 for k in ('reach_event_id','kyoku_id','player_id','team_id','start_year','reach_count_in_kyoku','reach_position','declaration_event_id','declaration_order','own_win','own_ron','own_tsumo','deal_in_count','draw_count','physical_remaining','available_tile_count','dora_indicator_tile_count'):r[k]=int(r[k])
 if r['reach_count_in_kyoku']>=2:byky[r['kyoku_id']].append(r)
con=sqlite3.connect(':memory:',uri=True);con.row_factory=sqlite3.Row
con.execute('ATTACH DATABASE ? AS raw',(db.resolve().as_uri()+'?mode=ro',))
# Same source mapping as Stage 2A events(). Fetch only the prefix required.
def events(ky,last):
 for row in con.execute('SELECT id,type,event_order FROM raw.event WHERE kyoku_id=? AND event_order<=? ORDER BY event_order,id',(ky,last)):
  e=dict(row);k=e['type']
  if k in ('ron','tsumo','ryukyoku'):yield e;continue
  require(k in ('haipai','draw','discard','reach','dora_indicator',*TYPES),'unexpected event type')
  d=dict(con.execute(f'SELECT * FROM raw.{k}_event WHERE event_id=?',(e['id'],)).fetchone())
  e.update(actor=d.get('actor_player_id'),target=d.get('target_player_id'),tile=d.get('tile'),hand=d.get('hand'),block=d.get('block'),accepted=d.get('is_accepted'),declaration=d.get('is_reach_declaration'),rinshan=d.get('is_rinshan'),wall=d.get('wall_remaining_count'),dora_type=d.get('dora_type'))
  if k=='dora_indicator':e['tile']=d['dora_indicator_tile']
  yield e
pairs=[];snapshots=[];errors=[];audits=Counter()
pairfields='kyoku_id snapshot_event_id snapshot_order entrant_position player_id target_id team_id start_year stage own_position target_position new_pair applicable reason own_waits target_waits own_visible target_visible own_physical target_physical own_unseen target_unseen visible_class physical_class unseen_class own_win own_ron own_tsumo deal_in draw'.split()
for ky,rs in sorted(byky.items()):
 rs.sort(key=lambda r:r['reach_position']);assert len(rs)==rs[0]['reach_count_in_kyoku']
 at={r['declaration_event_id']:r for r in rs};active=[];rp=Inventory();fault=None
 # Independent direct DB snapshot for each participating player's waits and counts.
 records=defaultdict(dict)
 for z in con.execute('SELECT p.* FROM raw.player_tenpai_state p JOIN raw.event e ON e.id=p.event_id WHERE e.kyoku_id=?',(ky,)):
  if z['event_id'] in at:records[z['event_id']][z['player_id']]=dict(z)
 try:ev=list(events(ky,max(r['declaration_order'] for r in rs)))
 except Exception as e:ev=[];fault=repr(e)
 seen=set()
 def snapshot(entrant,eid,err):
  pos=entrant['reach_position'];active=rs[:pos];info={}
  if err is None:
   try:pub,priv,known=rp.snapshot()
   except Exception as ex:err=repr(ex)
  for r in active:
   p=r['player_id'];z=records[eid].get(p);reason=err or '';w=()
   v=ph=u=None
   if not reason:
    if z is None:reason='missing_exact_tenpai_snapshot'
    elif len(rp.hands[p])+3*len(rp.melds[p])!=13:reason='abnormal_effective_tile_count'
    else:
     w=waits(z['waiting_tiles']);decl=waits(r['waiting_tiles'])
     if not w or w!=decl:reason='wait_types_disagree_with_declaration'
     else:
      v=remaining(w,pub+priv[p]);u=remaining(w,known);ph=u+sum(counts(rp.omote)[t] for t in w)
      # Two independent checks: wall from dealt/drawn, and DB exact snapshot.
      independent=sum(4-rp.dealt_drawn[t] for t in w)
      if not(0<=u<=v and ph==independent and u==z['available_tile_count'] and ph==z['available_tile_count']+z['dora_indicator_tile_count']):
       reason='inventory_or_db_count_mismatch'
      if p==entrant['player_id']:
       if ph!=r['physical_remaining']:reason='sql01_count_mismatch'
   ok=not reason;audits['snapshots']+=1;audits['matched' if ok else 'unresolved']+=1
   info[p]=(w,v,ph,u,reason)
   snapshots.append(dict(kyoku_id=ky,snapshot_event_id=eid,entrant_position=pos,player_id=p,waiting_tiles=','.join(w),visible=v,physical=ph,unseen_wall=u,db_available=z['available_tile_count'] if z else None,db_dora=z['dora_indicator_tile_count'] if z else None,applicable=int(ok),reason=reason))
  for a,b in itertools.permutations(active,2):
   aw,av,ap,au,ae=info[a['player_id']];bw,bv,bp,bu,be=info[b['player_id']]
   valid=not(ae or be);reason=';'.join(sorted(set(x for x in (ae,be) if x)))
   pairs.append(dict(kyoku_id=ky,snapshot_event_id=eid,snapshot_order=entrant['declaration_order'],entrant_position=pos,player_id=a['player_id'],target_id=b['player_id'],team_id=a['team_id'],start_year=a['start_year'],stage=a['stage'],own_position=a['reach_position'],target_position=b['reach_position'],new_pair=int(max(a['reach_position'],b['reach_position'])==pos),applicable=int(valid),reason=reason,own_waits=','.join(aw),target_waits=','.join(bw),own_visible=av,target_visible=bv,own_physical=ap,target_physical=bp,own_unseen=au,target_unseen=bu,visible_class=sign(av-bv) if valid else None,physical_class=sign(ap-bp) if valid else None,unseen_class=sign(au-bu) if valid else None,own_win=a['own_win'],own_ron=a['own_ron'],own_tsumo=a['own_tsumo'],deal_in=int(a['deal_in_count']>0),draw=int(a['draw_count']>0)))
 for e in ev:
  if fault is None:
   try:rp.step(e)
   except Exception as ex:fault=repr(ex)
  if e['id'] in at:
   entrant=at[e['id']];seen.add(e['id'])
   snapshot(entrant,e['id'],fault)
 for eid,r in at.items():
  if eid not in seen:snapshot(r,eid,fault or 'declaration_missing')
 if fault:errors.append(dict(kyoku_id=ky,error=fault))
 if len(snapshots)%1000<10:print('snapshots',len(snapshots),flush=True)
write(out/'battle_pairs.csv',pairs,pairfields)
write(out/'snapshot_audit.csv',snapshots)
# Explicit SQL columns; avoid duplicate scope columns by using a renamed input view.
con.execute('CREATE TABLE battle_pairs('+','.join(k+(' TEXT' if k in ('stage','reason','own_waits','target_waits','visible_class','physical_class','unseen_class') else ' INTEGER') for k in pairfields)+')')
con.executemany('INSERT INTO battle_pairs VALUES ('+','.join('?' for _ in pairfields)+')',[tuple(r[k] for k in pairfields) for r in pairs])
rows=[dict(r) for r in con.execute(Path('sql/reach_battle_wait_compare_v01.sql').read_text())]
write(out/'battle_wait_metrics.csv',rows)
new=[r for r in pairs if r['new_pair']];valid=[r for r in new if r['applicable']]
exp=sum(len(rs)*(len(rs)-1) for rs in byky.values());expall=sum(sum(i*(i-1) for i in range(2,len(rs)+1)) for rs in byky.values())
key=lambda r:(r['kyoku_id'],r['snapshot_event_id'],r['player_id'],r['target_id'])
m={key(r):r for r in pairs};flip={'advantage':'disadvantage','disadvantage':'advantage','equal':'equal'}
scopes=('all','player','team','season','stage','season_stage','player_season','player_stage','player_season_stage','team_season','team_stage','team_season_stage')
axes={'visible':'visible_class','physical':'physical_class','unseen_wall':'unseen_class','combined':None}
names=('pair_count','win_count','ron_count','tsumo_count','deal_in_count','draw_count')
expected=defaultdict(Counter)
for r in valid:
 for scope in scopes:
  g=(scope,r['player_id'] if scope.startswith('player') else None,r['team_id'] if scope.startswith('team') else None,r['start_year'] if 'season' in scope else None,r['stage'] if 'stage' in scope else None)
  for axis,col in axes.items():
   cl=r[col] if col else r['visible_class']+'_'+r['physical_class']
   expected[g+(axis,cl)].update(dict(zip(names,(1,r['own_win'],r['own_ron'],r['own_tsumo'],r['deal_in'],r['draw']))))
ks=('scope','player_id','team_id','start_year','stage','axis','class')
actual={tuple(r[k] for k in ks):r for r in rows}
checks={'rounds':len(byky)==4458,'new_pair_count':len(new)==exp,'all_snapshot_pair_count':len(pairs)==expall,'unique':len(m)==len(pairs),'pair_reciprocity':all((r['kyoku_id'],r['snapshot_event_id'],r['target_id'],r['player_id']) in m and m[(r['kyoku_id'],r['snapshot_event_id'],r['target_id'],r['player_id'])]['applicable']==r['applicable'] and (not r['applicable'] or all(m[(r['kyoku_id'],r['snapshot_event_id'],r['target_id'],r['player_id'])][k]==flip[r[k]] for k in ('visible_class','physical_class','unseen_class'))) for r in pairs),'scope_counts':len(actual)==len(rows) and set(actual)==set(expected) and all(all(r[k]==expected[g][k] for k in names) for g,r in actual.items()),'rates':all(abs(r['fulfillment_pct']-100*r['win_count']/r['pair_count'])<1e-10 and r['win_count']==r['ron_count']+r['tsumo_count'] for r in rows),'no_unresolved':audits['unresolved']==0 and not errors}
report={'db_sha256':digest,'source_run':46243720865,'sql03_run':46249069474,'source_csv_sha256':sha(src/'reach_common_detail.csv'),'checks':checks,'rounds':len(byky),'new_directional_pairs':len(new),'all_directional_pairs':len(pairs),'valid_new_pairs':len(valid),'snapshot_audit':dict(audits),'unresolved_reasons':dict(Counter(r['reason'] for r in snapshots if not r['applicable'])),'replay_errors':errors[:20],'scope_rows':len(rows),'all':[r for r in rows if r['scope']=='all'],'limitations':['pair-level denominators, not unique reach counts','physical includes exposed dora indicators, unseen_wall excludes them as Stage 6','SQL01 all-reach visible reconstruction and point reconciliation not completed','per-wait role evidence not exported','permanent storage pending']}
(out/'validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(report,ensure_ascii=False,indent=2),flush=True)
assert all(checks.values()),checks
