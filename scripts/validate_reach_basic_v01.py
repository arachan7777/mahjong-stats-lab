import csv, hashlib, json, sqlite3, sys
from collections import Counter, defaultdict
from pathlib import Path
from fractions import Fraction
db=Path(sys.argv[1])
src=Path(sys.argv[2])
out=Path('results/reach02');out.mkdir(parents=True,exist_ok=True)
def sha(p):
 with p.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
digest=sha(db)
assert digest=='105445b19f7ab829457b47dea49f24b97bc265eaf8aabb987da2379ba7f5c8cf',digest
prior=json.loads((src/'validation.json').read_text())
assert prior['db_sha256']==digest and all(prior['checks'].values()) and prior['rows']==22382
with (src/'reach_common_detail.csv').open(encoding='utf-8-sig',newline='') as f:
 details=list(csv.DictReader(f))
cols=('reach_event_id','kyoku_id','player_id','reach_position','own_win','own_ron','own_tsumo')
data=[tuple(int(r[k]) for k in cols) for r in details]
assert len(data)==len({x[0] for x in data})==prior['rows']
con=sqlite3.connect(':memory:',uri=True);con.row_factory=sqlite3.Row
con.execute('ATTACH DATABASE ? AS raw',(db.resolve().as_uri()+'?mode=ro',))
con.execute('CREATE TABLE reach_detail(reach_event_id INTEGER PRIMARY KEY,kyoku_id INTEGER NOT NULL,player_id INTEGER NOT NULL,reach_position INTEGER NOT NULL,own_win INTEGER NOT NULL,own_ron INTEGER NOT NULL,own_tsumo INTEGER NOT NULL,UNIQUE(kyoku_id,player_id))')
con.executemany('INSERT INTO reach_detail VALUES (?,?,?,?,?,?,?)',data)
rows=[dict(r) for r in con.execute(Path('sql/reach_basic_classification_v01.sql').read_text())]
# 独立照合：正本の成立イベント順をPythonで分類、和了は独立取得。
order=defaultdict(int);reference={}
for r in con.execute('SELECT r.event_id,e.kyoku_id,r.actor_player_id FROM raw.reach_event r JOIN raw.event e ON e.id=r.event_id WHERE r.is_accepted=1 ORDER BY e.kyoku_id,e.event_order,e.id'):
 order[r[1]]+=1;reference[r[0]]=(r[1],r[2],order[r[1]])
wins=defaultdict(set)
for r in con.execute("SELECT r.event_id,w.type FROM raw.reach_event r JOIN raw.event e ON e.id=r.event_id JOIN raw.event w ON w.kyoku_id=e.kyoku_id AND w.event_order>e.event_order JOIN raw.agari_event a ON a.event_id=w.id AND a.actor_player_id=r.actor_player_id WHERE r.is_accepted=1 AND w.type IN ('ron','tsumo')"):
 wins[r[0]].add(r[1])
ref_data={(eid,ky,p,pos,int(bool(wins[eid])),int('ron' in wins[eid]),int('tsumo' in wins[eid])) for eid,(ky,p,pos) in reference.items()}
rp={(x[1],x[2]):x[3:] for x in ref_data}
scopes=('all','player','team','season','stage','season_stage','player_season','player_stage','player_season_stage','team_season','team_stage','team_season_stage')
names=('played_kyoku','reach_count','first_count','chase_count','win_count','ron_count','tsumo_count','first_win','chase_win','first_ron','first_tsumo','chase_ron','chase_tsumo')
expected=defaultdict(Counter)
for x in con.execute('SELECT kpr.kyoku_id,kpr.player_id,gpr.team_id,ls.start_year,ss.stage FROM raw.kyoku_player_result kpr JOIN raw.kyoku k ON k.id=kpr.kyoku_id JOIN raw.game g ON g.id=k.game_id JOIN raw.game_player_result gpr ON gpr.game_id=g.id AND gpr.player_id=kpr.player_id JOIN raw.season_stage ss ON ss.id=g.season_stage_id JOIN raw.league_season ls ON ls.id=ss.league_season_id'):
 ky,p,t,y,s=x; pos,w,ron,tsumo=rp.get((ky,p),(0,0,0,0))
 f=pos==1;c=pos>1
 vals=(1,int(pos>0),int(f),int(c),w,ron,tsumo,w*f,w*c,ron*f,tsumo*f,ron*c,tsumo*c)
 for scope in scopes:
  key=(scope,p if scope.startswith('player') else None,t if scope.startswith('team') else None,y if 'season' in scope else None,s if 'stage' in scope else None)
  expected[key].update(dict(zip(names,vals)))
keys=('scope','player_id','team_id','start_year','stage')
actual={tuple(r[k] for k in keys):r for r in rows}
total=actual[('all',None,None,None,None)]
rates={'reach_pct':('reach_count','played_kyoku'),'first_pct':('first_count','reach_count'),'chase_pct':('chase_count','reach_count'),'first_per_kyoku_pct':('first_count','played_kyoku'),'chase_per_kyoku_pct':('chase_count','played_kyoku'),'fulfillment_pct':('win_count','reach_count'),'ron_pct':('ron_count','reach_count'),'tsumo_pct':('tsumo_count','reach_count'),'first_fulfillment_pct':('first_win','first_count'),'chase_fulfillment_pct':('chase_win','chase_count'),'first_ron_pct':('first_ron','first_count'),'first_tsumo_pct':('first_tsumo','first_count'),'chase_ron_pct':('chase_ron','chase_count'),'chase_tsumo_pct':('chase_tsumo','chase_count')}
checks={'source_rows_match_raw':set(data)==ref_data,
'participation_total':total['played_kyoku']==101748,
'baseline':(total['reach_count'],total['win_count'],total['ron_count'],total['tsumo_count'])==(22382,10651,5066,5585),
'unique_scope_keys':len(actual)==len(rows),
'raw_scope_counts':set(actual)==set(expected) and all(all(actual[k][n]==v[n] for n in names) for k,v in expected.items()),
'partition_totals':all(sum(r[n] for r in rows if r['scope']==scope)==total[n] for scope in scopes for n in names),
'classification_partition':all(r['first_count']+r['chase_count']==r['reach_count'] and r['first_win']+r['chase_win']==r['win_count'] and r['ron_count']+r['tsumo_count']==r['win_count'] and r['first_ron']+r['first_tsumo']==r['first_win'] and r['chase_ron']+r['chase_tsumo']==r['chase_win'] for r in rows),
'rates':all((r[k] is None if r[d]==0 else abs(r[k]-100*r[n]/r[d])<1e-10) for r in rows for k,(n,d) in rates.items())}
def write_csv(path,rs):
 with path.open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rs[0]));w.writeheader();w.writerows(rs)
write_csv(out/'reach_basic_metrics.csv',rows)
players=[r for r in rows if r['scope']=='player' and r['reach_count']>0]
ranking=sorted(players,key=lambda r:(-Fraction(r['win_count'],r['reach_count']),r['player_id']))
for r in ranking: r['fulfillment_rank']=1+sum(Fraction(x['win_count'],x['reach_count'])>Fraction(r['win_count'],r['reach_count']) for x in ranking)
write_csv(out/'reach_basic_player_ranking.csv',ranking)
report={'db_sha256':digest,'source_run':46243720865,'source_csv_sha256':sha(src/'reach_common_detail.csv'),'checks':checks,'scope_rows':len(rows),'scopes':list(scopes),'all':total,'players':len(players),'top10':[{k:r[k] for k in ('player_name','reach_count','win_count','fulfillment_pct','fulfillment_rank')} for r in ranking[:10]],'bottom10':[{k:r[k] for k in ('player_name','reach_count','win_count','fulfillment_pct','fulfillment_rank')} for r in ranking[-10:][::-1]]}
(out/'validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(report,ensure_ascii=False,indent=2),flush=True)
assert all(checks.values()),checks
