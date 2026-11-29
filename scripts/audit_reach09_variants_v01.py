import csv,json,sqlite3,hashlib
from pathlib import Path
from collections import Counter,defaultdict
def read(p):
 with open(p,encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
db=Path('/tmp/ml.sqlite3')
with db.open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()=='105445b19f7ab829457b47dea49f24b97bc265eaf8aabb987da2379ba7f5c8cf'
con=sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True);con.row_factory=sqlite3.Row
src=Path('/tmp/reach06');high=Path('/tmp/reach09')
v=json.loads((high/'validation.json').read_text());assert all(v['checks'].values())
d={r['reach_event_id']:r for r in read(high/'reach_high_detail.csv')}
p=defaultdict(dict)
for r in read(high/'reach_high_patterns.csv'):p[r['reach_event_id']][r['tile'],r['method']]=r
def norm(t):return '5'+t[1:] if t.startswith('0') else t
missing=[];affected=set();why=Counter();fouls=0;classification_impact=0
for r in read(src/'reach_wait_role_evidence.csv'):
 eid=r['reach_event_id'];t=r['waiting_tile'];method='ron' if r['is_ron_agari']=='1' else 'tsumo'
 if (t,method) in p[eid]:continue
 a=d[eid];own=Counter(a['hand'].split(','))
 for b in con.execute('SELECT tiles FROM player_state_called_block WHERE event_id=? AND player_id=?',(a['declaration_event_id'],a['player_id'])):
  own.update(b[0].split(','))
 alternatives=[q for (tile,m),q in p[eid].items() if norm(tile)==norm(t) and m==method]
 assert alternatives
 f=[dict(x) for x in con.execute('SELECT * FROM foul_play WHERE kyoku_id=?',(a['kyoku_id'],))]
 same=[x for x in f if str(x['actor_player_id'])==a['player_id']]
 cap=1 if t.startswith('0') else 3 if t[0]=='5' and t[1]!='z' else 4
 reason='own_variant_exhausted' if own[t]>=cap else 'other'
 why[reason]+=1;fouls+=bool(f);affected.add(eid)
 missing.append(dict(reach_event_id=eid,kyoku_id=a['kyoku_id'],player=a['player_name'],waiting_tile=t,method=method,own_variant_count=own[t],cap=cap,reason=reason,alternatives=[(x['tile'],x['points']) for x in alternatives],foul_records=f,same_player_foul=same,tier=a['tier'],min_points=a['min_points']))
assert len(missing)==v['audit']['matrix_variant_unmatched']==28
out=Path('results/reach09_audit');out.mkdir(parents=True,exist_ok=True)
report={'rows':len(missing),'reaches':len(affected),'reasons':dict(why),'foul_rows':fouls,'same_player_foul_rows':sum(bool(x['same_player_foul']) for x in missing),'foul_kyoku':len({x['kyoku_id'] for x in missing if x['foul_records']}),'all_normalized_legal_patterns_matched':True,'examples':missing[:4]}
(out/'audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2));(out/'all_28.json').write_text(json.dumps(missing,ensure_ascii=False,indent=2))
print('AUDIT_RESULT '+json.dumps(report,ensure_ascii=False),flush=True)
