import csv,hashlib,json,sqlite3,sys
from collections import Counter,defaultdict
from pathlib import Path
from fractions import Fraction
from reach04_inventory import Inventory,remaining,counts,require
from reach04_replay import normal,TYPES,block
db,src,prev=map(Path,sys.argv[1:4])
out=Path('results/reach06');out.mkdir(parents=True,exist_ok=True)
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):
 with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def write(p,rows,fields=None):
 with p.open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=fields or list(rows[0]));w.writeheader();w.writerows(rows)
def waits(s):return tuple(sorted(set(normal(t.strip()) for t in s.split(',') if t.strip())))
digest=sha(db);assert digest=='105445b19f7ab829457b47dea49f24b97bc265eaf8aabb987da2379ba7f5c8cf'
v1=json.loads((src/'validation.json').read_text());v4=json.loads((prev/'validation.json').read_text())
assert v1['db_sha256']==v4['db_sha256']==digest and all(v1['checks'].values()) and all(v4['checks'].values())
assert sha(src/'reach_common_detail.csv')==v4['source_csv_sha256']
byky=defaultdict(list);details=read(src/'reach_common_detail.csv')
ints=('reach_event_id','kyoku_id','player_id','team_id','start_year','reach_count_in_kyoku','reach_position','declaration_event_id','declaration_order','own_win','own_ron','own_tsumo','deal_in_count','other_win_count','draw_count','physical_remaining','available_tile_count','dora_indicator_tile_count','matrix_rows','matrix_wait_types')
for r in details:
 for k in ints:r[k]=int(r[k])
 r['own_agari_points']=int(r['own_agari_points']) if r['own_agari_points'] else None
 byky[r['kyoku_id']].append(r)
assert len(details)==len({r['reach_event_id'] for r in details})==22382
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

# Same source mapping as SQL04; independent public exposure counter never removes called discards.
def expose(c,e):
 k=e['type']
 if k=='discard' or (k=='dora_indicator' and e['dora_type']=='omote'):c[normal(e['tile'])]+=1
 elif k in ('chi','pon','daiminkan'):
  b=counts(block(e['block']));b[normal(e['tile'])]-=1;c.update(b)
 elif k=='ankan':c[normal(e['tile'])]+=4
 elif k=='shominkan':c[normal(e['tile'])]+=1
# Per-matrix role evidence, not a union of all possible yaku.
ignored={'立直','門前清自摸和','一発','裏ドラ','海底摸月','河底撈魚','嶺上開花','搶槓'}
role_rows=[];enriched=[];bad=[];audit=Counter()
prior={(int(r['snapshot_event_id']),int(r['player_id'])):r for r in read(prev/'snapshot_audit.csv') if r['applicable']=='1'}
for ky,rs in sorted(byky.items()):
 rp=Inventory();pub2=Counter();at={r['declaration_event_id']:r for r in rs};seen=set();fault=None
 def snapshot(r,err):
  eid=r['declaration_event_id'];p=r['player_id'];w=waits(r['waiting_tiles']);v=None
  reason=err or ''
  if not reason:
   try:
    pub,private,known=rp.snapshot()
    require(pub==pub2,'independent public exposure mismatch')
    require(len(rp.hands[p])+3*len(rp.melds[p])==13,'abnormal effective count')
    require(Counter(rp.hands[p])==Counter(r['hand'].split(',')),'DB own hand mismatch')
    v=remaining(w,pub+private[p]);u=remaining(w,known)
    require(0<=u<=v and u==r['available_tile_count'],'remaining DB mismatch')
    require(u+sum(counts(rp.omote)[t] for t in w)==r['physical_remaining'],'physical DB mismatch')
    if (eid,p) in prior:
     require(v==int(prior[eid,p]['visible']) and r['physical_remaining']==int(prior[eid,p]['physical']),'SQL04 disagreement')
     audit['sql04_matched']+=1
   except Exception as ex:reason=repr(ex);v=None
  # Preserve source matrix per waiting tile and winning method.
  role_groups=defaultdict(list)
  for z in con.execute("""SELECT m.id,m.waiting_tile,m.is_ron_agari,y.name,ty.han
   FROM raw.tenpai_agari_matrix m LEFT JOIN raw.tenpai_yaku ty ON ty.tenpai_agari_matrix_id=m.id
   LEFT JOIN raw.yaku_name y ON y.id=ty.yaku_name_id WHERE m.event_id=? AND m.player_id=? ORDER BY m.id,y.name""",(eid,p)):
   role_groups[(z[0],z[1],z[2])].append((z[3],z[4]))
  require(len(role_groups)==r['matrix_rows']>0,'matrix row count')
  require(len({k[1] for k in role_groups})==r['matrix_wait_types'],'matrix wait count')
  union={name for a in role_groups.values() for name,han in a if name}
  require(union==set(r['possible_yaku'].split(',')),'SQL01 role union mismatch')
  role_only=True
  for (mid,t,ron),roles in role_groups.items():
   names={name for name,han in roles if name}
   extra=names-ignored
   only='立直' in names and not extra
   role_only &= only
   role_rows.append(dict(reach_event_id=r['reach_event_id'],declaration_event_id=eid,player_id=p,matrix_id=mid,waiting_tile=t,is_ron_agari=ron,yaku=json.dumps(roles,ensure_ascii=False),additional_yaku=','.join(sorted(extra)),riichi_only=int(only)))
  # Independent SQL predicate agrees with each matrix classification.
  independent=con.execute("""SELECT NOT EXISTS(
    SELECT 1 FROM raw.tenpai_agari_matrix m WHERE m.event_id=? AND m.player_id=? AND (
    NOT EXISTS(SELECT 1 FROM raw.tenpai_yaku ty JOIN raw.yaku_name y ON y.id=ty.yaku_name_id WHERE ty.tenpai_agari_matrix_id=m.id AND y.name='立直')
    OR EXISTS(SELECT 1 FROM raw.tenpai_yaku ty JOIN raw.yaku_name y ON y.id=ty.yaku_name_id WHERE ty.tenpai_agari_matrix_id=m.id AND y.name NOT IN ('立直','門前清自摸和','一発','裏ドラ','海底摸月','河底撈魚','嶺上開花','搶槓'))))""",(eid,p)).fetchone()[0]
  require(int(role_only)==independent,'role predicate mismatch')
  audit['role_matched']+=1
  enriched.append(dict(r,visible_remaining=v,riichi_only=int(role_only),applicable=int(not reason),reason=reason))
  audit['matched' if not reason else 'unresolved']+=1
  if reason:bad.append(dict(reach_event_id=r['reach_event_id'],kyoku_id=ky,reason=reason))
 try:ev=list(events(ky,max(r['declaration_order'] for r in rs)))
 except Exception as ex:ev=[];fault=repr(ex)
 for e in ev:
  if fault is None:
   try:expose(pub2,e);rp.step(e)
   except Exception as ex:fault=repr(ex)
  if e['id'] in at:
   seen.add(e['id']);snapshot(at[e['id']],fault)
 for eid,r in at.items():
  if eid not in seen:snapshot(r,fault or 'missing declaration')
 if len(enriched)%2000<4:print('reaches',len(enriched),'audit',dict(audit),flush=True)
write(out/'reach_enriched_detail.csv',enriched)
write(out/'reach_wait_role_evidence.csv',role_rows)
(out/'unresolved.json').write_text(json.dumps(bad,ensure_ascii=False,indent=2))
cols=('reach_event_id','kyoku_id','player_id','team_id','start_year','stage','visible_remaining','riichi_only','applicable','own_win','own_ron','own_tsumo','deal_in_count','other_win_count','draw_count','own_agari_points')
con.execute('CREATE TABLE reach_detail('+','.join(k+(' TEXT' if k=='stage' else ' INTEGER')+(' PRIMARY KEY' if k=='reach_event_id' else '') for k in cols)+',UNIQUE(kyoku_id,player_id))')
con.executemany('INSERT INTO reach_detail VALUES ('+','.join('?' for _ in cols)+')',[tuple(r[k] for k in cols) for r in enriched])
rows=[dict(r) for r in con.execute(Path('sql/reach_garakuta_v01.sql').read_text())]
scopes=('all','player','team','season','stage','season_stage','player_season','player_stage','player_season_stage','team_season','team_stage','team_season_stage')
cats=('all','visible_le3','visible_le2','riichi_only','garakuta','super_garakuta','unresolved')
names=('reach_count','win_count','ron_count','tsumo_count','deal_in_count','other_win_count','draw_count','agari_points_sum')
expected=defaultdict(Counter);groups=set()
for r in enriched:
 v=r['visible_remaining'];ok=r['applicable'];only=r['riichi_only']
 cc=['all']
 if only:cc+=['riichi_only']
 if not ok:cc+=['unresolved']
 else:
  if v<=3:cc+=['visible_le3']+(['garakuta'] if only else [])
  if v<=2:cc+=['visible_le2']+(['super_garakuta'] if only else [])
 vals=(1,r['own_win'],r['own_ron'],r['own_tsumo'],int(r['deal_in_count']>0),int(r['other_win_count']>0),int(r['draw_count']>0),r['own_agari_points'] or 0)
 for scope in scopes:
  g=(scope,r['player_id'] if scope.startswith('player') else None,r['team_id'] if scope.startswith('team') else None,r['start_year'] if 'season' in scope else None,r['stage'] if 'stage' in scope else None)
  groups.add(g)
  for c in cc:expected[g+(c,)].update(dict(zip(names,vals)))
keys=('scope','player_id','team_id','start_year','stage','category')
actual={tuple(r[k] for k in keys):r for r in rows};total={c:actual[('all',None,None,None,None,c)] for c in cats}
checks={'coverage':len(enriched)==len({r['reach_event_id'] for r in enriched})==22382 and {r['reach_event_id'] for r in enriched}=={r['reach_event_id'] for r in details},
'role_coverage':audit['role_matched']==22382 and len(role_rows)==sum(r['matrix_rows'] for r in details),
'sql04_overlap':audit['sql04_matched']==sum((r['declaration_event_id'],r['player_id']) in prior for r in details),
'no_unresolved':not bad,
'scope_counts':len(actual)==len(rows) and set(actual)=={g+(c,) for g in groups for c in cats} and all(all(r[k]==expected[g][k] for k in names) for g,r in actual.items()),
'cross_scope_totals':all(sum(r[k] for r in rows if r['scope']==s and r['category']==c)==total[c][k] for s in scopes for c in cats for k in names),
'subsets':all(actual[g+('super_garakuta',)]['reach_count']<=actual[g+('garakuta',)]['reach_count']<=min(actual[g+('visible_le3',)]['reach_count'],actual[g+('riichi_only',)]['reach_count']) and actual[g+('super_garakuta',)]['reach_count']<=actual[g+('visible_le2',)]['reach_count']<=actual[g+('visible_le3',)]['reach_count'] for g in groups),
'baseline':(total['all']['reach_count'],total['all']['win_count'],total['all']['ron_count'],total['all']['tsumo_count'])==(22382,10651,5066,5585),
'rates':all(r['win_count']==r['ron_count']+r['tsumo_count'] and (r['fulfillment_pct'] is None if not r['reach_count'] else abs(r['fulfillment_pct']-100*r['win_count']/r['reach_count'])<1e-10) and abs(r['occurrence_pct']-100*r['reach_count']/actual[g[:-1]+('all',)]['reach_count'])<1e-10 for g,r in actual.items())}
write(out/'reach_garakuta_metrics.csv',rows)
report={'db_sha256':digest,'source_run':46243720865,'sql04_run':46249997834,'source_csv_sha256':sha(src/'reach_common_detail.csv'),'checks':checks,'audit':dict(audit),'role_rows':len(role_rows),'scope_rows':len(rows),'all':{c:{k:r[k] for k in (*names,'occurrence_pct','fulfillment_pct','ron_pct','tsumo_pct','deal_in_pct','draw_pct','avg_agari_points')} for c,r in total.items()},'unresolved_reasons':dict(Counter(r['reason'] for r in bad)),'limitations':['garakuta and super_garakuta are provisional research definitions; visible-only counts preserved','role condition uses DB matrix at declaration; does not infer hypothetical red winning tile outside DB matrix','kyoku net reconciliation and deviation scores pending','permanent storage pending']}
(out/'validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(report,ensure_ascii=False,indent=2),flush=True)
assert all(checks.values()),checks
