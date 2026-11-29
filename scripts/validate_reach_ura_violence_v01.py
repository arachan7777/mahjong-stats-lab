import csv,json,sqlite3,sys,hashlib,statistics
from pathlib import Path
from collections import Counter,defaultdict
from fractions import Fraction
from reach09_score import score
db,src=map(Path,sys.argv[1:3]);out=Path('results/reach10');out.mkdir(parents=True,exist_ok=True)
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):
 with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def write(name,rs,fields=None):
 with (out/name).open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=fields or list(rs[0]));w.writeheader();w.writerows(rs)
digest=sha(db);assert digest=='105445b19f7ab829457b47dea49f24b97bc265eaf8aabb987da2379ba7f5c8cf'
v=json.loads((src/'validation.json').read_text());assert v['db_sha256']==digest and all(v['checks'].values())
base=read(src/'reach_enriched_detail.csv');assert len(base)==len({r['reach_event_id'] for r in base})==22382
assert all(r['applicable']=='1' for r in base)
assert sum(int(r['riichi_only']) for r in base)==1898
assert sum(int(r['own_win']) for r in base if r['riichi_only']=='1')==955
con=sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True);con.row_factory=sqlite3.Row
sql=Path('sql/ura_dora_reach_agari_v01.sql').read_text()
sql=sql[:sql.index('by_player AS (')].rstrip().rstrip(',')+'''
SELECT s.*,a.han,a.fu,a.is_yakuman,a.agari_points,r.reach_event_id
FROM scored_reach_agari s JOIN agari_event a ON a.event_id=s.agari_event_id
JOIN accepted_reaches r ON r.kyoku_id=s.kyoku_id AND r.player_id=s.player_id
'''
wins={str(r['reach_event_id']):dict(r) for r in con.execute(sql)}
assert len(wins)==10651 and sum(int(r['own_win']) for r in base)==10651
# Independent actual ura count directly from source role records.
roles=defaultdict(Counter)
for r in con.execute('SELECT a.agari_event_id,n.name,a.han FROM agari_yaku a JOIN yaku_name n ON n.id=a.yaku_name_id'):
 roles[r['agari_event_id']][r['name']]+=r['han']
assert all(w['ura_tiles']==roles[w['agari_event_id']]['裏ドラ'] for w in wins.values())
data=[];hits=[];errors=[]
for r in base:
 eid=r['reach_event_id'];w=wins.get(eid);only=int(r['riichi_only']);win=int(r['own_win']);assert bool(w)==bool(win)
 ura=0;actual=None;without=None;hit=0;han=None;fu=None;method=None;rolestr=None
 if w:
  assert w['kyoku_id']==int(r['kyoku_id']) and w['player_id']==int(r['player_id'])
  assert w['agari_points']==int(r['own_agari_points'])
  assert (w['agari_type']=='ron')==bool(int(r['own_ron']))
  ura=w['ura_tiles'];actual=w['agari_points'];han=w['han'];fu=w['fu'];method=w['agari_type'];y=roles[w['agari_event_id']];rolestr=json.dumps(dict(y),ensure_ascii=False,sort_keys=True)
  if only:
   assert '立直' in y or w['is_yakuman'],(eid,dict(y))
   if not w['is_yakuman']:
    dealer=r['player_wind']=='1z';tsumo=method=='tsumo'
    calc=score(han,fu,tsumo,dealer);without=score(han-ura,fu,tsumo,dealer)
    if calc!=actual or sum(y.values())!=han:errors.append(dict(eid=eid,actual=actual,calc=calc,han=han,fu=fu,yaku=dict(y)))
    threshold=12000 if dealer else 8000
    assert without<=calc
    hit=int(ura>0 and actual>=threshold and without<threshold)
   else:
    # Yakuman value cannot be increased by ura; not an eligible crossing.
    assert ura==0,(eid,ura)
 rr=dict(reach_event_id=eid,kyoku_id=r['kyoku_id'],game_id=r['game_id'],round=r['round'],honba_count=r['honba_count'],player_id=r['player_id'],player_name=r['player_name'],team_id=r['team_id'],team_name=r['team_name'],start_year=r['start_year'],stage=r['stage'],player_wind=r['player_wind'],riichi_only=only,own_win=win,agari_event_id=w['agari_event_id'] if w else None,agari_type=method,ura_tiles=ura,han=han,fu=fu,actual_points=actual,points_without_ura=without,increment=actual-without if without is not None else None,yaku=rolestr,violence=hit)
 data.append(rr)
 if hit:hits.append(rr)
assert not errors,errors[:10]
assert all(x['riichi_only'] and x['own_win'] and x['ura_tiles']>0 for x in hits)
assert len(data)==22382 and len({x['reach_event_id'] for x in data})==22382
write('detail.csv',data);write('violence_events.csv',hits,list(data[0]))
# Primary rate: all accepted riichi denominator. Zero hits retained, no minimum.
scopes=('all','player','team','season','stage','season_stage','player_season','player_stage','player_season_stage','team_season','team_stage','team_season_stage')
groups=defaultdict(Counter);names={r['player_id']:r['player_name'] for r in data};teams={r['team_id']:r['team_name'] for r in data}
for r in data:
 for s in scopes:
  g=(s,r['player_id'] if s.startswith('player') else '',r['team_id'] if s.startswith('team') else '',r['start_year'] if 'season' in s else '',r['stage'] if 'stage' in s else '')
  z=groups[g];z['denominator']+=1;z['numerator']+=r['violence'];z['riichi_only_count']+=r['riichi_only'];z['riichi_only_wins']+=r['riichi_only']*r['own_win']
  if r['violence']:
   z['ron']+=r['agari_type']=='ron';z['tsumo']+=r['agari_type']=='tsumo';z['points_sum']+=r['actual_points'];z['increment_sum']+=r['increment']
cols=['scope','player_id','team_id','start_year','stage'];metrics=[]
for g,z in sorted(groups.items()):
 n=z['numerator'];d=z['denominator']
 metrics.append(dict(zip(cols,g),player_name=names.get(g[1],''),team_name=teams.get(g[2],''),numerator=n,denominator=d,rate=100*n/d,riichi_only_count=z['riichi_only_count'],riichi_only_wins=z['riichi_only_wins'],ron=z['ron'],tsumo=z['tsumo'],points_sum=z['points_sum'],increment_sum=z['increment_sum']))
assert all(sum(r['numerator'] for r in metrics if r['scope']==s)==len(hits) and sum(r['denominator'] for r in metrics if r['scope']==s)==22382 for s in scopes)
# Independent SQL count over derived event flags.
con.execute('CREATE TEMP TABLE flags(reach_event_id INTEGER PRIMARY KEY,player_id INTEGER,start_year INTEGER,violence INTEGER)')
con.executemany('INSERT INTO flags VALUES(?,?,?,?)',[(r['reach_event_id'],r['player_id'],r['start_year'],r['violence']) for r in data])
for r in metrics:
 if r['scope'] in ('all','player','player_season'):
  q='SELECT COUNT(*),SUM(violence) FROM flags';args=[]
  if r['player_id']:q+=' WHERE player_id=?';args.append(int(r['player_id']))
  if r['start_year']:q+=' AND start_year=?';args.append(int(r['start_year']))
  assert tuple(con.execute(q,args).fetchone())==(r['denominator'],r['numerator'])
write('metrics.csv',metrics)
groups2=defaultdict(list)
for r in metrics:
 if r['scope'].startswith(('player','team')):groups2[(r['scope'],r['start_year'],r['stage'])].append(r)
ranking=[]
for g,rs in groups2.items():
 ratios=[Fraction(r['numerator'],r['denominator']) for r in rs];m=statistics.mean(map(float,ratios));sd=statistics.pstdev(map(float,ratios))
 for r,f in zip(rs,ratios):ranking.append(dict(r,rank=1+sum(x>f for x in ratios),eligible_count=len(rs),deviation_score=50+10*(float(f)-m)/sd if sd else None))
ranking.sort(key=lambda r:(r['scope'],r['start_year'],r['stage'],r['rank'],r['player_name'],r['team_name']))
write('rankings.csv',ranking)
report={'db_sha256':digest,'checks':'all passed','reaches':len(data),'reach_wins':len(wins),'riichi_only':1898,'riichi_only_wins':955,'score_mismatches':len(errors),'ura_violence_count':len(hits),'rate_pct':100*len(hits)/len(data),'ura_distribution':dict(Counter(r['ura_tiles'] for r in hits)),'all':next(r for r in metrics if r['scope']=='all'),'top10':[r for r in ranking if r['scope']=='player'][:10],'current_top10':[r for r in ranking if r['scope']=='player_season' and r['start_year']=='2026'][:10],'highest_points':sorted(hits,key=lambda r:-r['actual_points'])[:5],'limitations':['declared riichi-only inherits SQL06 as approved; actual later incidental yaku/dora retained in no-ura recalculation','denominator all accepted riichi; not a conditional rate among riichi-only hands']}
(out/'validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2));print('URA_REPORT '+json.dumps(report,ensure_ascii=False),flush=True)
