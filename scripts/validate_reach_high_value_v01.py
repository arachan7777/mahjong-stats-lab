import csv,hashlib,json,sqlite3,sys
from collections import Counter,defaultdict
from pathlib import Path
from fractions import Fraction
from reach04_replay import Replay,normal,TYPES
from reach04_inventory import Inventory,require
from reach09_waits import evaluate_waits
from reach09_score import score
db,src,prev=map(Path,sys.argv[1:4])
out=Path('results/reach09');out.mkdir(parents=True,exist_ok=True)
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):
 with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def write(p,rows,fields=None):
 with p.open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=fields or list(rows[0]));w.writeheader();w.writerows(rows)
digest=sha(db);assert digest=='105445b19f7ab829457b47dea49f24b97bc265eaf8aabb987da2379ba7f5c8cf'
v1=json.loads((src/'validation.json').read_text());v6=json.loads((prev/'validation.json').read_text())
assert v1['db_sha256']==v6['db_sha256']==digest and all(v1['checks'].values()) and all(v6['checks'].values())
assert sha(src/'reach_common_detail.csv')==v6['source_csv_sha256']
base={r['reach_event_id']:r for r in read(src/'reach_common_detail.csv')}
details=read(prev/'reach_enriched_detail.csv')
assert len(base)==len(details)==len({r['reach_event_id'] for r in details})==22382
assert all(all(r[k]==v for k,v in base[r['reach_event_id']].items()) and r['applicable']=='1' for r in details)
matrix=defaultdict(list)
for r in read(prev/'reach_wait_role_evidence.csv'):matrix[int(r['reach_event_id'])].append(r)
assert len(matrix)==22382 and sum(map(len,matrix.values()))==81467
byky=defaultdict(list)
ints=('reach_event_id','kyoku_id','player_id','team_id','start_year','reach_position','reach_count_in_kyoku','declaration_event_id','declaration_order','own_win','own_ron','own_tsumo','deal_in_count','other_win_count','draw_count','physical_remaining','is_furiten')
for r in details:
 for k in ints:r[k]=int(r[k])
 r['own_agari_points']=int(r['own_agari_points']) if r['own_agari_points'] else None
 byky[r['kyoku_id']].append(r)
con=sqlite3.connect(':memory:',uri=True);con.row_factory=sqlite3.Row
con.execute('ATTACH DATABASE ? AS raw',(db.resolve().as_uri()+'?mode=ro',))
def events(ky,last):
 for row in con.execute('SELECT id,type,event_order FROM raw.event WHERE kyoku_id=? AND event_order<=? ORDER BY event_order,id',(ky,last)):
  e=dict(row);k=e['type']
  if k in ('ron','tsumo','ryukyoku'):yield e;continue
  require(k in ('haipai','draw','discard','reach','dora_indicator',*TYPES),'unexpected event type')
  d=dict(con.execute(f'SELECT * FROM raw.{k}_event WHERE event_id=?',(e['id'],)).fetchone())
  e.update(actor=d.get('actor_player_id'),target=d.get('target_player_id'),tile=d.get('tile'),hand=d.get('hand'),block=d.get('block'),accepted=d.get('is_accepted'),declaration=d.get('is_reach_declaration'),rinshan=d.get('is_rinshan'),wall=d.get('wall_remaining_count'),dora_type=d.get('dora_type'))
  if k=='dora_indicator':e['tile']=d['dora_indicator_tile']
  yield e

def tier(p,dealer):
 for name,n in [('yakuman_plus',48000 if dealer else 32000),('sanbaiman',36000 if dealer else 24000),('baiman',24000 if dealer else 16000),('haneman',18000 if dealer else 12000),('mangan',12000 if dealer else 8000)]:
  if p>=n:return name
 return 'not_high'
# Independent arithmetic examples (parent/child, ron/tsumo, kiriage, counted limit).
for dealer in (False,True):
 for tsumo in (False,True):
  for han,fu,n in [(4,30,1),(3,60,1),(5,30,1),(6,30,1.5),(8,30,2),(11,30,3),(13,30,3)]:
   assert score(han,fu,tsumo,dealer)==int((12000 if dealer else 8000)*n)
  assert score(4,20,tsumo,dealer)<(12000 if dealer else 8000)
  assert score(0,0,tsumo,dealer,1)==(48000 if dealer else 32000)
enriched=[];pattern_rows=[];discrepancies=[];errors=[];audit=Counter()
for ky,rs in sorted(byky.items()):
 rp=Replay();at={r['declaration_event_id']:r for r in rs};seen=set()
 for e in events(ky,max(r['declaration_order'] for r in rs)):
  rp.step(e)
  if e['id'] not in at:continue
  r=at[e['id']];p=r['player_id'];eid=r['reach_event_id'];seen.add(e['id'])
  try:
   h=rp.hands[p];m=rp.melds[p];dealer=r['player_wind']=='1z';furiten=bool(r['is_furiten'])
   require(Counter(h)==Counter(r['hand'].split(',')) and p in rp.reaches and all(k=='ankan' for k,b in m),'source state mismatch')
   waits,patterns,_=evaluate_waits(h,m,r['player_wind'],r['round'][:2],rp.omote,True,bool(rp.declarations[p]),furiten)
   expected={normal(t) for t in r['waiting_tiles'].split(',')}
   require({normal(t) for t in waits}==expected,'wait shape mismatch')
   valid=[x for x in patterns if x['eligible']]
   require(valid and {normal(x['tile']) for x in valid}==expected,'no legal pattern')
   actual_pairs={(normal(x['tile']),x['method']) for x in valid}
   db_pairs={(normal(x['waiting_tile']),'ron' if x['is_ron_agari']=='1' else 'tsumo') for x in matrix[eid]}
   require(actual_pairs==db_pairs,'matrix legal pair mismatch')
   # Each structurally possible red/ordinary variant is evaluated independently.
   # A public-dead or mountain-empty tile is not excluded from hand value.
   minp=min(x['points'] for x in valid);maxp=max(x['points'] for x in valid)
   selected=tier(minp,dealer)
   for x in valid:
    pattern_rows.append(dict(reach_event_id=eid,tile=x['tile'],method=x['method'],han=x['han'],fu=x['fu'],points=x['points'],yakuman=int(x['yakuman']),yaku=json.dumps(x['yaku'],ensure_ascii=False,sort_keys=True)))
   lookup={(x['tile'],x['method']):x for x in valid}
   for row in matrix[eid]:
    key=(row['waiting_tile'],'ron' if row['is_ron_agari']=='1' else 'tsumo')
    if key not in lookup:
     audit['matrix_variant_unmatched']+=1;continue
    x=lookup[key];raw={k:v for k,v in json.loads(row['yaku']) if k}
    if raw!=x['yaku']:
     discrepancies.append(dict(reach_event_id=eid,tile=key[0],method=key[1],db_yaku=json.dumps(raw,ensure_ascii=False,sort_keys=True),calc_yaku=json.dumps(x['yaku'],ensure_ascii=False,sort_keys=True),han=x['han'],fu=x['fu'],points=x['points']))
    else:audit['matrix_yaku_exact']+=1
   enriched.append(dict(r,tier=selected,min_points=minp,max_points=maxp,legal_patterns=len(valid),double_riichi=int(bool(rp.declarations[p]))))
   audit['matched']+=1
  except Exception as ex:errors.append(dict(reach_event_id=eid,kyoku_id=ky,error=repr(ex)))
 require(seen==set(at),'declaration not found')
 if len(enriched)%2000<4:print('evaluated',len(enriched),'errors',len(errors),flush=True)
write(out/'reach_high_detail.csv',enriched)
write(out/'reach_high_patterns.csv',pattern_rows)
write(out/'matrix_yaku_differences.csv',discrepancies,['reach_event_id','tile','method','db_yaku','calc_yaku','han','fu','points'])
(out/'errors.json').write_text(json.dumps(errors,ensure_ascii=False,indent=2))
print('EVAL_AUDIT',json.dumps(dict(audit,errors=len(errors),matrix_yaku_differences=len(discrepancies),examples=errors[:10]),ensure_ascii=False),flush=True)
assert not errors and len(enriched)==22382
cols=('reach_event_id','kyoku_id','player_id','team_id','start_year','stage','tier','physical_remaining','reach_position','reach_count_in_kyoku','own_win','own_ron','own_tsumo','deal_in_count','other_win_count','draw_count','own_agari_points')
con.execute('CREATE TABLE reach_detail('+','.join(k+(' TEXT' if k in ('stage','tier') else ' INTEGER')+(' PRIMARY KEY' if k=='reach_event_id' else '') for k in cols)+',UNIQUE(kyoku_id,player_id))')
con.executemany('INSERT INTO reach_detail VALUES ('+','.join('?' for _ in cols)+')',[tuple(r[k] for k in cols) for r in enriched])
rows=[dict(r) for r in con.execute(Path('sql/reach_high_value_v01.sql').read_text())]
scopes=('all','player','team','season','stage','season_stage','player_season','player_stage','player_season_stage','team_season','team_stage','team_season_stage')
cats=('all','high','not_high','mangan','haneman','baiman','sanbaiman','yakuman_plus','high_first','high_chase','high_multi','high_zero','high_one','high_two_plus')
names=('reach_count','win_count','ron_count','tsumo_count','deal_in_count','other_win_count','draw_count','agari_points_sum')
expected=defaultdict(Counter);groups=set()
for r in enriched:
 cc=['all',r['tier']]
 if r['tier']!='not_high':
  cc+=['high','high_first' if r['reach_position']==1 else 'high_chase','high_zero' if r['physical_remaining']==0 else 'high_one' if r['physical_remaining']==1 else 'high_two_plus']
  if r['reach_count_in_kyoku']>=2:cc+=['high_multi']
 vals=(1,r['own_win'],r['own_ron'],r['own_tsumo'],int(r['deal_in_count']>0),int(r['other_win_count']>0),int(r['draw_count']>0),r['own_agari_points'] or 0)
 for s in scopes:
  g=(s,r['player_id'] if s.startswith('player') else None,r['team_id'] if s.startswith('team') else None,r['start_year'] if 'season' in s else None,r['stage'] if 'stage' in s else None)
  groups.add(g)
  for c in cc:expected[g+(c,)].update(dict(zip(names,vals)))
keys=('scope','player_id','team_id','start_year','stage','category')
actual={tuple(r[k] for k in keys):r for r in rows};total={c:actual[('all',None,None,None,None,c)] for c in cats}
parts=[('high','not_high'),('mangan','haneman','baiman','sanbaiman','yakuman_plus'),('high_first','high_chase'),('high_zero','high_one','high_two_plus')]
checks={'source':len(enriched)==22382,'no_errors':not errors,'score_examples':True,'legal_pairs':audit['matched']==22382,'independent_counts':len(actual)==len(rows) and set(actual)=={g+(c,) for g in groups for c in cats} and all(all(r[k]==expected[g][k] for k in names) for g,r in actual.items()),'partition':all(sum(actual[g+(c,)][k] for c in part)==actual[g+(('all' if i==0 else 'high'),)][k] for g in groups for k in names for i,part in enumerate(parts)),'baseline':(total['all']['reach_count'],total['all']['win_count'],total['all']['ron_count'],total['all']['tsumo_count'])==(22382,10651,5066,5585),'zero_no_tsumo':total['high_zero']['tsumo_count']==0,'rates':all(r['win_count']==r['ron_count']+r['tsumo_count'] and (r['fulfillment_pct'] is None if not r['reach_count'] else abs(r['fulfillment_pct']-100*r['win_count']/r['reach_count'])<1e-10) for r in rows)}
write(out/'reach_high_metrics.csv',rows)
rank=[]
for metric,num,den in [('occurrence','reach_count',None),('fulfillment','win_count','reach_count')]:
 rs=[r.copy() for r in rows if r['scope']=='player' and r['category']=='high' and (r['reach_count'] or metric=='occurrence')]
 for r in rs:r['ranking_metric']=metric;r['ranking_denominator']=r[den] if den else actual[('player',r['player_id'],None,None,None,'all')]['reach_count'];r['ranking_numerator']=r[num]
 f=lambda r:Fraction(r['ranking_numerator'],r['ranking_denominator'])
 rs.sort(key=lambda r:(-f(r),r['player_id']))
 for r in rs:r['rank']=1+sum(f(x)>f(r) for x in rs)
 rank.extend(rs)
write(out/'reach_high_player_ranking.csv',rank)
report={'db_sha256':digest,'source_run':46250810395,'checks':checks,'audit':dict(audit),'pattern_rows':len(pattern_rows),'matrix_yaku_differences':len(discrepancies),'scope_rows':len(rows),'all':{c:{k:r[k] for k in (*names,'occurrence_pct','fulfillment_pct','ron_pct','tsumo_pct','deal_in_pct','draw_pct','avg_agari_points')} for c,r in total.items()},'top5':{m:[{k:r[k] for k in ('player_name','ranking_numerator','ranking_denominator','rank')} for r in rank if r['ranking_metric']==m][:5] for m in ('occurrence','fulfillment')},'limitations':['independent score arithmetic, legal matrix pair match; role differences separately preserved, not claimed reconciled','ordinary/red variants possible from own hand only; no exclusion by public depletion or physical wall count','permanent storage and source revision pending']}
(out/'validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
print('REPORT',json.dumps(report,ensure_ascii=False),flush=True)
assert all(checks.values()),checks
