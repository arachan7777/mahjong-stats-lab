import csv,json,hashlib
from pathlib import Path
from fractions import Fraction
from collections import defaultdict
from statistics import mean,pstdev
src=Path('/tmp/reach02');out=Path('results/reach_basic_ranking');out.mkdir(parents=True,exist_ok=True)
v=json.loads((src/'validation.json').read_text())
assert v['db_sha256']=='105445b19f7ab829457b47dea49f24b97bc265eaf8aabb987da2379ba7f5c8cf' and all(v['checks'].values())
def read(p):
 with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
rows=read(src/'reach_basic_metrics.csv');players=[r for r in rows if r['scope']=='player'];total=next(r for r in rows if r['scope']=='all')
assert len(players)==56 and int(total['reach_count'])==22382 and int(total['played_kyoku'])==101748
metrics=[('リーチ率','reach_count','played_kyoku','reach_pct'),('先制リーチ率','first_count','reach_count','first_pct'),('追っかけリーチ率','chase_count','reach_count','chase_pct'),('リーチ成就率','win_count','reach_count','fulfillment_pct'),('先制リーチ成就率','first_win','first_count','first_fulfillment_pct'),('追っかけリーチ成就率','chase_win','chase_count','chase_fulfillment_pct'),('ロン成就率','ron_count','reach_count','ron_pct'),('ツモ成就率','tsumo_count','reach_count','tsumo_pct'),('先制リーチ局率','first_count','played_kyoku','first_per_kyoku_pct'),('追っかけリーチ局率','chase_count','played_kyoku','chase_per_kyoku_pct'),('先制ロン成就率','first_ron','first_count','first_ron_pct'),('先制ツモ成就率','first_tsumo','first_count','first_tsumo_pct'),('追っかけロン成就率','chase_ron','chase_count','chase_ron_pct'),('追っかけツモ成就率','chase_tsumo','chase_count','chase_tsumo_pct')]
# Compare within the same period/stage and entity type; never pool player and team rates.
groups=defaultdict(list)
for r in rows:
 if r['scope'].startswith(('player','team')):groups[(r['scope'],r['start_year'],r['stage'])].append(r)
result=[];report={}
for group,rs in sorted(groups.items()):
 for label,n,d,pct in metrics:
  eligible=[]
  for r in rs:
   a,b=int(r[n]),int(r[d])
   assert 0<=a<=b
   if not b:
    assert not r[pct];continue
   f=Fraction(a,b);assert abs(float(r[pct])-100*float(f))<1e-9
   eligible.append((f,r,a,b))
  eligible.sort(key=lambda x:(-x[0],int(x[1]['player_id'] or x[1]['team_id'])))
  fs=[float(x[0])*100 for x in eligible];mu=mean(fs) if fs else None;sd=pstdev(fs) if fs else None
  local=[]
  for f,r,a,b in eligible:
   rank=1+sum(x[0]>f for x in eligible)
   rr=dict(scope=group[0],start_year=group[1],stage=group[2],metric=label,player_id=r['player_id'],player_name=r['player_name'],team_id=r['team_id'],team_name=r['team_name'],numerator=a,denominator=b,rate=100*float(f),rank=rank,eligible_count=len(eligible),deviation_score=(50+10*(100*float(f)-mu)/sd if sd else None))
   local.append(rr)
  result.extend(local)
  assert all(local[i]['rank']<=local[i+1]['rank'] for i in range(len(local)-1))
  if group==('player','',''):
   assert sum(x[2] for x in eligible)==int(total[n]) and sum(x[3] for x in eligible)==int(total[d])
   report[label]={'all':[int(total[n]),int(total[d])],'players':len(local),'top10':[[r['rank'],r['player_name'],r['numerator'],r['denominator'],r['deviation_score']] for r in local[:10]],'bottom10':[[r['rank'],r['player_name'],r['numerator'],r['denominator'],r['deviation_score']] for r in local[-10:][::-1]]}
  if sd:
   assert abs(mean([r['deviation_score'] for r in local])-50)<1e-9
   assert abs(pstdev([r['deviation_score'] for r in local])-10)<1e-9
assert len(report)==14
with (out/'rankings.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.DictWriter(f,fieldnames=list(result[0]));w.writeheader();w.writerows(result)
with (out/'all_player_rankings.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.DictWriter(f,fieldnames=list(result[0]));w.writeheader();w.writerows(r for r in result if r['scope']=='player')
m={'source_run':46247287765,'db_sha256':v['db_sha256'],'source_csv_sha256':hashlib.sha256((src/'reach_basic_metrics.csv').read_bytes()).hexdigest(),'rows':len(result),'groups':len(groups),'metrics':len(metrics),'deviation_definition':'unweighted eligible entity rates; population standard deviation; higher rate means higher score, not strength; zero variance blank','checks':'all passed','all_player':report}
(out/'validation.json').write_text(json.dumps(m,ensure_ascii=False,indent=2))
print('RANKING_REPORT '+json.dumps(m,ensure_ascii=False))
