import csv,hashlib,json,sqlite3,sys
from collections import Counter,defaultdict
from pathlib import Path
from fractions import Fraction
db,src,prev,pure=map(Path,sys.argv[1:5])
out=Path('results/reach08');out.mkdir(parents=True,exist_ok=True)
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):
 with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def write(p,rows):
 with p.open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
digest=sha(db);assert digest=='105445b19f7ab829457b47dea49f24b97bc265eaf8aabb987da2379ba7f5c8cf'
v1,v6,v7=[json.loads((x/'validation.json').read_text()) for x in (src,prev,pure)]
assert all(v['db_sha256']==digest and all(v['checks'].values()) for v in (v1,v6,v7))
assert sha(src/'reach_common_detail.csv')==v6['source_csv_sha256']==v7['source_csv_sha256']
assert sha(prev/'reach_enriched_detail.csv')==v7['enriched_sha256']
base={r['reach_event_id']:r for r in read(src/'reach_common_detail.csv')}
enriched=read(prev/'reach_enriched_detail.csv')
assert len(base)==len(enriched)==len({r['reach_event_id'] for r in enriched})==22382
assert {r['reach_event_id'] for r in enriched}==set(base)
assert all(all(r[k]==v for k,v in base[r['reach_event_id']].items()) for r in enriched)
cols=('reach_event_id','kyoku_id','player_id','team_id','start_year','stage','reach_position','waiting_type','waiting_tiles','tile_type_count','visible_remaining','physical_remaining','applicable','own_win','own_ron','own_tsumo','deal_in_count','other_win_count','draw_count','own_agari_points')
texts={'stage','waiting_type','waiting_tiles'}
data=[dict(zip(cols,(r[k] if k in texts else int(r[k]) if r[k] else None for k in cols))) for r in enriched]
def norm(s):return '5'+s[1:] if s.startswith('0') else s
def types(s):return len({norm(t.strip()) for t in s.split(',') if t.strip()})
con=sqlite3.connect(':memory:',uri=True);con.row_factory=sqlite3.Row
con.execute('ATTACH DATABASE ? AS raw',(db.resolve().as_uri()+'?mode=ro',))
con.execute('CREATE TABLE reach_detail('+','.join(k+(' TEXT' if k in texts else ' INTEGER')+(' PRIMARY KEY' if k=='reach_event_id' else '') for k in cols)+',UNIQUE(kyoku_id,player_id))')
con.executemany('INSERT INTO reach_detail VALUES ('+','.join('?' for _ in cols)+')',[tuple(r[k] for k in cols) for r in data])
# Independent direct DB read of the declaration snapshots, and event-order classification.
raw=list(con.execute("""SELECT r.event_id,e.kyoku_id,r.actor_player_id,e.event_order,d.id,pts.waiting_type,pts.waiting_tiles,pts.tile_type_count,pts.available_tile_count+pts.dora_indicator_tile_count
 FROM raw.reach_event r JOIN raw.event e ON e.id=r.event_id
 JOIN raw.event d ON d.kyoku_id=e.kyoku_id AND d.event_order=e.event_order+1
 JOIN raw.discard_event de ON de.event_id=d.id AND de.actor_player_id=r.actor_player_id AND de.is_reach_declaration=1
 JOIN raw.player_tenpai_state pts ON pts.event_id=d.id AND pts.player_id=r.actor_player_id AND pts.is_actor=1
 WHERE r.is_accepted=1 ORDER BY e.kyoku_id,e.event_order,e.id"""))
positions=Counter();rawref={}
for eid,ky,p,order,de,shape,w,n,ph in raw:
 positions[ky]+=1;rawref[eid]=(ky,p,positions[ky],shape,w,n,ph,de)
assert len(raw)==len(rawref)==22382
shapes={'両面','単騎','シャンポン','カンチャン','ペンチャン','ノベタン','亜両面','複合形'}
scopes=('all','player','team','season','stage','season_stage','player_season','player_stage','player_season_stage','team_season','team_stage','team_season_stage')
names=('reach_count','win_count','ron_count','tsumo_count','deal_in_count','other_win_count','draw_count','agari_points_sum')
expected=defaultdict(Counter);groups=set();pure_shapes=defaultdict(Counter);mismatches=[]
for r in data:
 eid=r['reach_event_id'];ky,p,pos,shape,w,n,ph,de=rawref[eid]
 assert (ky,p,pos,shape,w,n,ph,de)==(r['kyoku_id'],r['player_id'],r['reach_position'],r['waiting_type'],r['waiting_tiles'],r['tile_type_count'],r['physical_remaining'],int(base[str(eid)]['declaration_event_id']))
 if n!=types(w):mismatches.append({'reach_event_id':eid,'recorded':n,'normalized':types(w),'waiting_tiles':w})
assert not mismatches,mismatches[:10]
rows=[dict(r) for r in con.execute(Path('sql/reach_wait_shape_v01.sql').read_text())]
for r in data:
 shape=r['waiting_type'];n=r['tile_type_count'];v=r['visible_remaining'];ph=r['physical_remaining'];pos=r['reach_position'];tg=str(n) if n<=2 else '3+';order='first' if pos==1 else 'chase'
 assert r['applicable']==1 and shape in shapes and n>=1 and v>=0 and ph>=0
 cats={'all':'all','shape':shape,'tile_types':tg,'shape_physical':f'{shape}:{ph}','shape_visible':f'{shape}:{v}','shape_order':f'{shape}:{order}','order_physical':f'{order}:{ph}','order_visible':f'{order}:{v}','tile_types_physical':f'{tg}:{ph}','tile_types_visible':f'{tg}:{v}','shape_types':f'{shape}:{tg}'}
 vals=(1,r['own_win'],r['own_ron'],r['own_tsumo'],int(r['deal_in_count']>0),int(r['other_win_count']>0),int(r['draw_count']>0),r['own_agari_points'] or 0)
 for s in scopes:
  g=(s,r['player_id'] if s.startswith('player') else None,r['team_id'] if s.startswith('team') else None,r['start_year'] if 'season' in s else None,r['stage'] if 'stage' in s else None)
  groups.add(g)
  for a,c in cats.items():expected[g+(a,c)].update(dict(zip(names,vals)))
  if pos==1 and v>=1 and shape in ('単騎','シャンポン','カンチャン','ペンチャン'):pure_shapes[g+(shape,)].update(dict(zip(names,vals)))
keys=('scope','player_id','team_id','start_year','stage','axis','category')
actual={tuple(r[k] for k in keys):r for r in rows};total=actual[('all',None,None,None,None,'all','all')]
axes=('all','shape','tile_types','shape_physical','shape_visible','shape_order','order_physical','order_visible','tile_types_physical','tile_types_visible','shape_types')
parts=defaultdict(Counter)
for g,r in actual.items():parts[g[:-1]].update({k:r[k] for k in names})
prior6={};prior7={}
def grp(r):return tuple(r[k] if k in ('scope','stage','category') and r[k] else int(r[k]) if r[k] else None for k in ('scope','player_id','team_id','start_year','stage','category'))
for r in read(prev/'reach_garakuta_metrics.csv'):prior6[grp(r)]=r
for r in read(pure/'reach_pure_garakuta_metrics.csv'):prior7[grp(r)]=r
shmap={'単騎':'pure_tanki','シャンポン':'pure_shanpon','カンチャン':'pure_kanchan','ペンチャン':'pure_penchan'}
# Marginals of the combined tables must exactly reproduce each original axis.
marg=defaultdict(Counter)
for g,r in actual.items():
 if g[-2] in ('shape_physical','shape_visible','shape_order','shape_types'):
  marg[g[:-2]+(g[-2],g[-1].split(':')[0])].update({k:r[k] for k in names})
 if g[-2] in ('tile_types_physical','tile_types_visible'):
  marg[g[:-2]+(g[-2],g[-1].split(':')[0])].update({k:r[k] for k in names})
rates={'fulfillment_pct':('win_count','reach_count'),'ron_pct':('ron_count','reach_count'),'tsumo_pct':('tsumo_count','reach_count'),'deal_in_pct':('deal_in_count','reach_count'),'other_win_pct':('other_win_count','reach_count'),'draw_pct':('draw_count','reach_count')}
checks={'source_coverage':len(data)==len(raw)==22382,'raw_shape_waits_order_physical':True,'normalized_tile_types':not mismatches,
'eight_shapes':{r['waiting_type'] for r in data}==shapes,'no_unresolved':all(r['applicable']==1 for r in data),
'independent_counts':len(actual)==len(rows) and set(actual)==set(expected) and all(all(r[k]==expected[g][k] for k in names) for g,r in actual.items()),
'axis_partition':all(all(parts[g+(a,)][k]==actual[g+('all','all')][k] for k in names) for g in groups for a in axes),
'marginals':all(all(v[k]==actual[g[:-2]+('shape' if g[-2].startswith('shape') else 'tile_types',g[-1])][k] for k in names) for g,v in marg.items()),
'sql06_all':all(all(actual[g+('all','all')][k]==int(prior6[g+('all',)][k]) for k in names) for g in groups),
'sql07_pure_shapes':all(all(pure_shapes[g+(shape,)][k]==int(prior7[g+(cat,)][k]) for k in names) for g in groups for shape,cat in shmap.items()),
'baseline':(total['reach_count'],total['win_count'],total['ron_count'],total['tsumo_count'])==(22382,10651,5066,5585),
'rates':all(r['win_count']==r['ron_count']+r['tsumo_count'] and all(abs(r[k]-100*r[n]/r[d])<1e-10 for k,(n,d) in rates.items()) and abs(r['occurrence_pct']-100*r['reach_count']/actual[g[:-2]+('all','all')]['reach_count'])<1e-10 and (r['avg_agari_points'] is None if not r['win_count'] else abs(r['avg_agari_points']-r['agari_points_sum']/r['win_count'])<1e-10) for g,r in actual.items())}
write(out/'reach_wait_shape_metrics.csv',rows)
rank=[]
for axis in ('shape','tile_types'):
 for cat in sorted({r['category'] for r in rows if r['axis']==axis}):
  rs=[r.copy() for r in rows if r['scope']=='player' and r['axis']==axis and r['category']==cat]
  f=lambda r:Fraction(r['win_count'],r['reach_count'])
  rs.sort(key=lambda r:(-f(r),r['player_id']))
  for r in rs:r['fulfillment_rank']=1+sum(f(x)>f(r) for x in rs)
  rank.extend(rs)
write(out/'reach_wait_shape_player_ranking.csv',rank)
report={'db_sha256':digest,'source_run':46243720865,'sql06_run':46250810395,'sql07_run':46252417686,'source_csv_sha256':sha(src/'reach_common_detail.csv'),'enriched_sha256':sha(prev/'reach_enriched_detail.csv'),'checks':checks,'scope_rows':len(rows),'axes':list(axes),'scope_count':len(scopes),'all':[r for r in rows if r['scope']=='all' and r['axis'] in ('shape','tile_types','all')],'limitations':['zero-observation cells omitted rather than treated as zero rate','DB waiting_type is declaration shape, not actual winning tile shape','rankings only for shape and tile-type axes; deviation scores and net points not computed','permanent storage and final cross-study audit pending']}
(out/'validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(report,ensure_ascii=False,indent=2),flush=True)
assert all(checks.values()),checks
