import csv,json,sqlite3,hashlib,sys
from pathlib import Path
from collections import Counter,defaultdict
from fractions import Fraction
from reach04_replay import Replay,normal,TYPES,block,tile
from reach04_inventory import Inventory,remaining,counts,require
db,src=map(Path,sys.argv[1:3])
out=Path('results/reach09_public');out.mkdir(parents=True,exist_ok=True)
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):
 with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def write(p,rs,fields=None):
 with p.open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=fields or list(rs[0]));w.writeheader();w.writerows(rs)
digest=sha(db);assert digest=='105445b19f7ab829457b47dea49f24b97bc265eaf8aabb987da2379ba7f5c8cf'
v=json.loads((src/'validation.json').read_text());assert v['db_sha256']==digest and all(v['checks'].values())
data=read(src/'reach_high_detail.csv');assert len(data)==len({r['reach_event_id'] for r in data})==22382
patterns=defaultdict(list)
for r in read(src/'reach_high_patterns.csv'):
 r['points']=int(r['points']);patterns[r['reach_event_id']].append(r)
assert len(patterns)==22382 and sum(map(len,patterns.values()))==91757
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

def cap(t):return 1 if t.startswith('0') else 3 if t in ('5m','5p','5s') else 4
def kan(t):
 t=normal(t)
 return [t]*3+['0'+t[1]] if t in ('5m','5p','5s') else [t]*4
def expose(c,e):
 k=e['type']
 if k=='discard' or (k=='dora_indicator' and e['dora_type']=='omote'):c[tile(e['tile'])]+=1
 elif k in ('chi','pon','daiminkan'):
  b=Counter(block(e['block']));b[tile(e['tile'])]-=1;require(min(b.values())>=0,'called tile missing');c.update(b)
 elif k=='ankan':c.update(kan(tile(e['tile'])))
 elif k=='shominkan':c[tile(e['tile'])]+=1
def normalized(c):
 z=Counter()
 for t,n in c.items():z[normal(t)]+=n
 return z
by=defaultdict(list)
for r in data:by[int(r['kyoku_id'])].append(r)
res=[];changes=[];evidence=[];audit=Counter()
for ky,rs in sorted(by.items()):
 rp=Inventory();pub=Counter();rivers=Counter();at={int(r['declaration_event_id']):r for r in rs};seen=set()
 for e in events(ky,max(int(r['declaration_order']) for r in rs)):
  k=e['type']
  expose(pub,e)
  if k=='discard':rivers[tile(e['tile'])]+=1
  elif k in ('chi','pon','daiminkan'):rivers[tile(e['tile'])]-=1;require(rivers[tile(e['tile'])]>=0,'river negative')
  rp.step(e)
  if e['id'] not in at:continue
  r=at[e['id']];seen.add(e['id']);pid=int(r['player_id']);eid=r['reach_event_id'];own=Counter(r['hand'].split(','))
  # Public exposure derived only from observable actions; ankan all four implies exact red composition.
  # Independent exact counter from remaining rivers + public melds (ankan composition inferred by type) + indicators.
  pub2=rivers+Counter(rp.omote)
  for ms in rp.melds.values():
   for kind,b in ms:pub2.update(kan(b[0]) if kind=='ankan' else b)
  require(pub==pub2,'exact public count mismatch')
  require(own==Counter(rp.hands[pid]),'own hand mismatch')
  known=pub+own
  require(all(0<=n<=cap(t) for t,n in known.items()),'visible variant capacity')
  # Compare normalized public+own only; never consult other players concealed hands or wall.
  public_norm=normalized(pub);require(public_norm==rp.rivers+counts(rp.omote)+counts(t for ms in rp.melds.values() for _,b in ms for t in b),'normalized public mismatch')
  ws={normal(t) for t in r['waiting_tiles'].split(',')};nv=normalized(known)
  require(sum(4-nv[t] for t in ws)==int(r['visible_remaining']),'SQL06 visible remaining mismatch')
  ps=patterns[eid];require(len(ps)==int(r['legal_patterns']) and min(x['points'] for x in ps)==int(r['min_points']),'SQL09 source mismatch')
  # Primary: only refine red/ordinary choice when that wait type has visible remaining.
  # Keep fully exhausted types as structural scoring reference, unchanged from SQL09.
  primary=[];strict=[];removed=[]
  for x in ps:
   t=x['tile'];nt=normal(t);n=cap(t)-known[t];total=4-nv[nt]
   if n>0:strict.append(x)
   if nt not in ('5m','5p','5s') or total==0 or n>0:primary.append(x)
   else:removed.append(x)
   if nt in ('5m','5p','5s'):
    evidence.append(dict(reach_event_id=eid,tile=t,method=x['method'],points=x['points'],own_count=own[t],river_count=rivers[t],meld_count=pub2[t]-rivers[t]-Counter(rp.omote)[t],indicator_count=Counter(rp.omote)[t],visible_variant_remaining=n,visible_type_remaining=total,removed_primary=int(nt in ('5m','5p','5s') and total>0 and n==0)))
  require(primary,'primary empty')
  dealer=r['player_wind']=='1z';old=int(r['min_points']);new=min(x['points'] for x in primary);strict_min=min((x['points'] for x in strict),default=None)
  require(new>=old and (strict_min is None or strict_min>=new),'minimum monotonicity')
  a=tier(old,dealer);b=tier(new,dealer);c=tier(strict_min,dealer) if strict_min is not None else 'no_visible_wait'
  require(a==r['tier'],'source tier mismatch')
  require((strict_min is None)==(int(r['visible_remaining'])==0),'visible zero equivalence')
  rr=dict(reach_event_id=eid,kyoku_id=ky,player_id=r['player_id'],player_name=r['player_name'],team_id=r['team_id'],team_name=r['team_name'],start_year=r['start_year'],stage=r['stage'],old_min=old,public_red_min=new,all_visible_min=strict_min,old_tier=a,public_red_tier=b,all_visible_tier=c,removed_patterns=len(removed),visible_remaining=r['visible_remaining'],own_win=r['own_win'],own_ron=r['own_ron'],own_tsumo=r['own_tsumo'],deal_in_count=r['deal_in_count'],draw_count=r['draw_count'],own_agari_points=r['own_agari_points'],reach_position=r['reach_position'],reach_count_in_kyoku=r['reach_count_in_kyoku'],physical_remaining=r['physical_remaining'])
  res.append(rr)
  if removed:audit['affected_reaches']+=1;audit['removed_patterns']+=len(removed)
  if new!=old:audit['minimum_changed']+=1
  if a!=b:
   audit['tier_changed']+=1
   changes.append(dict(rr,waiting_tiles=r['waiting_tiles'],removed=json.dumps([dict(tile=x['tile'],method=x['method'],points=x['points'],own=own[x['tile']],public=pub[x['tile']]) for x in removed],ensure_ascii=False)))
  if a=='not_high' and b!='not_high':audit['new_high']+=1
  if c=='no_visible_wait':audit['no_visible_wait']+=1
 require(seen==set(at),'declaration coverage')
assert len(res)==22382 and len({r['reach_event_id'] for r in res})==22382
# SQL09 old and new all-scope comparison, plus 12-scope primary classification.
scopes=('all','player','team','season','stage','season_stage','player_season','player_stage','player_season_stage','team_season','team_stage','team_season_stage')
agg=defaultdict(Counter);trans=Counter();totals=defaultdict(Counter)
for r in res:
 for mode in ('old','public_red','all_visible'):
  t=r[mode+'_tier'];cats=['all',t]
  if t not in ('not_high','no_visible_wait'):
   cats+=['high','high_first' if int(r['reach_position'])==1 else 'high_chase','high_zero' if int(r['physical_remaining'])==0 else 'high_one' if int(r['physical_remaining'])==1 else 'high_two_plus']
   if int(r['reach_count_in_kyoku'])>=2:cats+=['high_multi']
  vals=Counter(n=1,wins=int(r['own_win']),ron=int(r['own_ron']),tsumo=int(r['own_tsumo']),deal=int(int(r['deal_in_count'])>0),draw=int(int(r['draw_count'])>0),points=int(r['own_agari_points'] or 0))
  for cat in cats:totals[mode,cat].update(vals)
  if mode=='public_red':
   for s in scopes:
    g=(s,r['player_id'] if s.startswith('player') else '',r['team_id'] if s.startswith('team') else '',r['start_year'] if 'season' in s else '',r['stage'] if 'stage' in s else '')
    for cat in cats:agg[g+(cat,)].update(vals)
 trans[(r['old_tier'],r['public_red_tier'])]+=1
old=totals['old','high'];new=totals['public_red','high'];assert (old['n'],old['wins'])==(5125,2233)
assert new['n']==old['n']+audit['new_high'] and sum(trans.values())==22382
assert all(totals[m,'all']['n']==22382 and totals[m,'all']['wins']==10651 for m in ('old','public_red','all_visible'))
assert all(sum(z['n'] for k,z in agg.items() if k[0]==s and k[-1]=='all')==22382 for s in scopes)
write(out/'public_red_detail.csv',res);write(out/'tier_changes.csv',changes,list(changes[0]) if changes else ['reach_event_id']);write(out/'five_variant_evidence.csv',evidence)
fields=['scope','player_id','team_id','start_year','stage','category']
rows=[]
for g,z in sorted(agg.items()):
 rows.append(dict(zip(fields,g),**dict(z),occurrence_pct=100*z['n']/agg[g[:-1]+('all',)]['n'],fulfillment_pct=100*z['wins']/z['n']))
write(out/'public_red_metrics.csv',rows)
names={r['player_id']:r['player_name'] for r in res}
ranking=[]
for metric in ('occurrence','fulfillment'):
 candidates=[]
 for pid,name in names.items():
  g=('player',pid,'','','');z=agg[g+('high',)];den=agg[g+('all',)]['n'] if metric=='occurrence' else z['n'];num=z['n'] if metric=='occurrence' else z['wins']
  if den:candidates.append((Fraction(num,den),name,num,den))
 candidates.sort(key=lambda x:(-x[0],x[1]))
 for f,name,n,d in candidates:ranking.append(dict(metric=metric,name=name,numerator=n,denominator=d,rank=1+sum(x[0]>f for x in candidates),rate=100*float(f)))
write(out/'public_red_ranking.csv',ranking)
report={'db_sha256':digest,'source_run':46268304273,'checks':'all passed','rows':len(res),'audit':dict(audit),'transitions':[{ 'old':a,'new':b,'count':n} for (a,b),n in sorted(trans.items())],'totals':{mode:{cat:dict(z) for (m,cat),z in totals.items() if m==mode} for mode in ('old','public_red','all_visible')},'new_high_examples':[r for r in changes if r['old_tier']=='not_high'][:8],'tier_change_examples':changes[:6],'top5':[r for r in ranking if r['rank']<=5],'limitations':['primary adjusts variants only when at least one tile of the same type is not publicly accounted for; fully exhausted types retain old structural score','all_visible is separate sensitivity analysis excluding every fully exposed variant, with no-visible-wait distinct; not a replacement definition','no other concealed hands or wall used for classification; physical remaining retained only for cross-tab']}
(out/'validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
print('PUBLIC_REPORT '+json.dumps(report,ensure_ascii=False),flush=True)
