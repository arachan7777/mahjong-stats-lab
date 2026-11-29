import csv,hashlib,json,sqlite3,sys,math
from collections import Counter,defaultdict
from pathlib import Path
from fractions import Fraction
db,src,prev=map(Path,sys.argv[1:4])
out=Path('results/reach07');out.mkdir(parents=True,exist_ok=True)
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):
 with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def write(p,rows):
 with p.open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
digest=sha(db);assert digest=='105445b19f7ab829457b47dea49f24b97bc265eaf8aabb987da2379ba7f5c8cf'
v1=json.loads((src/'validation.json').read_text());v6=json.loads((prev/'validation.json').read_text())
assert v1['db_sha256']==v6['db_sha256']==digest and all(v1['checks'].values()) and all(v6['checks'].values())
assert sha(src/'reach_common_detail.csv')==v6['source_csv_sha256']
base={r['reach_event_id']:r for r in read(src/'reach_common_detail.csv')}
enriched=read(prev/'reach_enriched_detail.csv')
assert len(base)==len(enriched)==len({r['reach_event_id'] for r in enriched})==22382
assert {r['reach_event_id'] for r in enriched}==set(base)
assert all(all(r[k]==v for k,v in base[r['reach_event_id']].items()) for r in enriched)
cols=('reach_event_id','kyoku_id','player_id','team_id','start_year','stage','reach_position','reach_count_in_kyoku','waiting_type','visible_remaining','physical_remaining','riichi_only','applicable','own_win','own_ron','own_tsumo','deal_in_count','other_win_count','draw_count','own_agari_points')
texts={'stage','waiting_type'}
data=[dict(zip(cols,(r[k] if k in texts else int(r[k]) if r[k] else None for k in cols))) for r in enriched]
con=sqlite3.connect(':memory:',uri=True);con.row_factory=sqlite3.Row
con.execute('ATTACH DATABASE ? AS raw',(db.resolve().as_uri()+'?mode=ro',))
con.execute('CREATE TABLE reach_detail('+','.join(k+(' TEXT' if k in texts else ' INTEGER')+(' PRIMARY KEY' if k=='reach_event_id' else '') for k in cols)+',UNIQUE(kyoku_id,player_id))')
con.executemany('INSERT INTO reach_detail VALUES ('+','.join('?' for _ in cols)+')',[tuple(r[k] for k in cols) for r in data])
rows=[dict(r) for r in con.execute(Path('sql/reach_pure_garakuta_v01.sql').read_text())]
# Independent raw checks for reach order, declaration wait shape and physical count.
raw=list(con.execute("""SELECT r.event_id,e.kyoku_id,r.actor_player_id,e.event_order,d.id,pts.waiting_type,pts.available_tile_count+pts.dora_indicator_tile_count
 FROM raw.reach_event r JOIN raw.event e ON e.id=r.event_id
 JOIN raw.event d ON d.kyoku_id=e.kyoku_id AND d.event_order=e.event_order+1
 JOIN raw.discard_event de ON de.event_id=d.id AND de.actor_player_id=r.actor_player_id AND de.is_reach_declaration=1
 JOIN raw.player_tenpai_state pts ON pts.event_id=d.id AND pts.player_id=r.actor_player_id AND pts.is_actor=1
 WHERE r.is_accepted=1 ORDER BY e.kyoku_id,e.event_order,e.id"""))
positions=Counter();rawcounts=Counter(x[1] for x in raw);rawref={}
for eid,ky,p,order,de,shape,ph in raw:
 positions[ky]+=1;rawref[eid]=(ky,p,positions[ky],rawcounts[ky],shape,ph,de)
assert len(raw)==len(rawref)==22382
scopes=('all','player','team','season','stage','season_stage','player_season','player_stage','player_season_stage','team_season','team_stage','team_season_stage')
cats=('all','first','first_bad','pure','pure_zero','pure_one','pure_two_plus','pure_riichi_only','pure_garakuta','pure_super_garakuta','pure_tanki','pure_shanpon','pure_kanchan','pure_penchan','pure_visible_one','pure_visible_two','pure_visible_three','pure_visible_four_plus','pure_multi','unresolved')
shape_map={'単騎':'pure_tanki','シャンポン':'pure_shanpon','カンチャン':'pure_kanchan','ペンチャン':'pure_penchan'}
names=('reach_count','win_count','ron_count','tsumo_count','deal_in_count','other_win_count','draw_count','agari_points_sum')
expected=defaultdict(Counter);groups=set();selected=[]
for r in data:
 ky,p,pos,nr,shape,ph,de=rawref[r['reach_event_id']]
 assert (ky,p,pos,nr,shape,ph,de)==(r['kyoku_id'],r['player_id'],r['reach_position'],r['reach_count_in_kyoku'],r['waiting_type'],r['physical_remaining'],int(base[str(r['reach_event_id'])]['declaration_event_id']))
 n=r['visible_remaining'];ok=r['applicable'];only=r['riichi_only']
 cc=['all']
 if not ok:cc+=['unresolved']
 if pos==1:
  cc+=['first']
  if shape in shape_map:
   cc+=['first_bad']
   if ok and n>=1:
    cc+=['pure',shape_map[shape],'pure_zero' if ph==0 else 'pure_one' if ph==1 else 'pure_two_plus','pure_visible_'+('one' if n==1 else 'two' if n==2 else 'three' if n==3 else 'four_plus')]
    if only:
     cc+=['pure_riichi_only']
     if n<=3:cc+=['pure_garakuta']
     if n<=2:cc+=['pure_super_garakuta']
    if nr>=2:cc+=['pure_multi']
    selected.append(dict(r,player_name=base[str(r['reach_event_id'])]['player_name'],team_name=base[str(r['reach_event_id'])]['team_name'],classification='pure'))
 vals=(1,r['own_win'],r['own_ron'],r['own_tsumo'],int(r['deal_in_count']>0),int(r['other_win_count']>0),int(r['draw_count']>0),r['own_agari_points'] or 0)
 for s in scopes:
  g=(s,p if s.startswith('player') else None,r['team_id'] if s.startswith('team') else None,r['start_year'] if 'season' in s else None,r['stage'] if 'stage' in s else None)
  groups.add(g)
  for c in cc:expected[g+(c,)].update(dict(zip(names,vals)))
keys=('scope','player_id','team_id','start_year','stage','category')
actual={tuple(r[k] for k in keys):r for r in rows};total={c:actual[('all',None,None,None,None,c)] for c in cats}
prior={}
for r in read(prev/'reach_garakuta_metrics.csv'):
 g=tuple(r[k] if k in ('scope','stage','category') and r[k] else int(r[k]) if r[k] else None for k in keys)
 prior[g]=r
parts=[('pure_zero','pure_one','pure_two_plus'),tuple(shape_map.values()),('pure_visible_one','pure_visible_two','pure_visible_three','pure_visible_four_plus')]
rates={'fulfillment_pct':('win_count','reach_count'),'ron_pct':('ron_count','reach_count'),'tsumo_pct':('tsumo_count','reach_count'),'deal_in_pct':('deal_in_count','reach_count'),'other_win_pct':('other_win_count','reach_count'),'draw_pct':('draw_count','reach_count')}
checks={'source_coverage':len(data)==len(raw)==22382,'raw_order_shape_physical':True,
'no_unresolved':all(r['applicable']==1 and r['visible_remaining']>=0 for r in data),
'selected_unique':len(selected)==len({r['reach_event_id'] for r in selected})==total['pure']['reach_count'],
'group_counts':len(actual)==len(rows) and set(actual)=={g+(c,) for g in groups for c in cats} and all(all(r[k]==expected[g][k] for k in names) for g,r in actual.items()),
'partition':all(sum(actual[g+(c,)][k] for c in part)==actual[g+('pure',)][k] for g in groups for k in names for part in parts),
'subsets':all(actual[g+('pure_super_garakuta',)]['reach_count']<=actual[g+('pure_garakuta',)]['reach_count']<=actual[g+('pure_riichi_only',)]['reach_count']<=actual[g+('pure',)]['reach_count']<=actual[g+('first_bad',)]['reach_count']<=actual[g+('first',)]['reach_count']<=actual[g+('all',)]['reach_count'] and actual[g+('pure_garakuta',)]['reach_count']<=int(prior[g+('garakuta',)]['reach_count']) and actual[g+('pure_super_garakuta',)]['reach_count']<=int(prior[g+('super_garakuta',)]['reach_count']) for g in groups),
'sql06_all':all(all(actual[g+('all',)][k]==int(prior[g+('all',)][k]) for k in names) for g in groups),
'cross_scope_totals':all(sum(r[k] for r in rows if r['scope']==s and r['category']==c)==total[c][k] for s in scopes for c in cats for k in names),
'baseline':(total['all']['reach_count'],total['first']['reach_count'],total['all']['win_count'])==(22382,17589,10651),
'zero_no_tsumo':total['pure_zero']['tsumo_count']==0,
'rates':all(r['win_count']==r['ron_count']+r['tsumo_count'] and all(r[k] is None if r[d]==0 else abs(r[k]-100*r[n]/r[d])<1e-10 for k,(n,d) in rates.items()) and abs(r['occurrence_pct']-100*r['reach_count']/actual[g[:-1]+('all',)]['reach_count'])<1e-10 and (r['avg_agari_points'] is None if not r['win_count'] else abs(r['avg_agari_points']-r['agari_points_sum']/r['win_count'])<1e-10) for g,r in actual.items())}
write(out/'reach_pure_garakuta_metrics.csv',rows);write(out/'reach_pure_garakuta_detail.csv',selected)
ranking=[]
for metric,num,den in [('occurrence','reach_count',None),('fulfillment','win_count','reach_count')]:
 rs=[r.copy() for r in rows if r['scope']=='player' and r['category']=='pure' and (r['reach_count'] or metric=='occurrence')]
 for r in rs:r['ranking_metric']=metric;r['ranking_denominator']=r[den] if den else actual[('player',r['player_id'],None,None,None,'all')]['reach_count'];r['ranking_numerator']=r[num]
 f=lambda r:Fraction(r['ranking_numerator'],r['ranking_denominator'])
 rs.sort(key=lambda r:(-f(r),r['player_id']))
 for r in rs:r['rank']=1+sum(f(x)>f(r) for x in rs)
 ranking.extend(rs)
write(out/'reach_pure_garakuta_player_ranking.csv',ranking)
report={'db_sha256':digest,'source_run':46243720865,'sql06_run':46250810395,'source_csv_sha256':sha(src/'reach_common_detail.csv'),'enriched_sha256':sha(prev/'reach_enriched_detail.csv'),'checks':checks,'scope_rows':len(rows),'selected':len(selected),'all':{c:{k:r[k] for k in (*names,'occurrence_pct','fulfillment_pct','ron_pct','tsumo_pct','deal_in_pct','draw_pct','avg_agari_points')} for c,r in total.items()},'top5':{m:[{k:r[k] for k in ('player_name','ranking_numerator','ranking_denominator','rank')} for r in ranking if r['ranking_metric']==m][:5] for m in ('occurrence','fulfillment')},'selected_players':[{k:r[k] for k in ('player_name','ranking_numerator','ranking_denominator','rank','ranking_metric')} for r in ranking if r['player_name'] in ('前原雄大','佐々木寿人')],'limitations':['provisional four bad wait types; no score restriction; first accepted reach is proxy for initiative, not first tenpai or actual psychological advantage','visible counts reused from verified SQL06, not replayed again','dead-wall imprisonment intersection and net point reconciliation pending','deviation scores and permanent storage pending']}
(out/'validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(report,ensure_ascii=False,indent=2),flush=True)
assert all(checks.values()),checks
