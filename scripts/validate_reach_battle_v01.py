import csv,hashlib,json,sqlite3,sys
from collections import Counter,defaultdict
from pathlib import Path
from fractions import Fraction
db,src,prev=map(Path,sys.argv[1:4])
out=Path('results/reach03');out.mkdir(parents=True,exist_ok=True)
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):
 with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def write(p,rows):
 with p.open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
digest=sha(db);assert digest=='105445b19f7ab829457b47dea49f24b97bc265eaf8aabb987da2379ba7f5c8cf'
v1=json.loads((src/'validation.json').read_text());v2=json.loads((prev/'validation.json').read_text())
assert v1['db_sha256']==v2['db_sha256']==digest and all(v1['checks'].values()) and all(v2['checks'].values())
assert sha(src/'reach_common_detail.csv')==v2['source_csv_sha256']
cols=('reach_event_id','kyoku_id','player_id','team_id','start_year','stage','reach_count_in_kyoku','reach_position','own_win','own_ron','own_tsumo','deal_in_count','other_win_count','draw_count','own_agari_points')
data=[tuple(r[k] if k=='stage' else int(r[k]) if r[k] else None for k in cols) for r in read(src/'reach_common_detail.csv')]
assert len(data)==len({r[0] for r in data})==22382
con=sqlite3.connect(':memory:',uri=True);con.row_factory=sqlite3.Row
con.execute('ATTACH DATABASE ? AS raw',(db.resolve().as_uri()+'?mode=ro',))
con.execute('CREATE TABLE reach_detail('+','.join(k+(' TEXT' if k=='stage' else ' INTEGER')+(' PRIMARY KEY' if k=='reach_event_id' else '') for k in cols)+',UNIQUE(kyoku_id,player_id))')
con.executemany('INSERT INTO reach_detail VALUES ('+','.join('?' for _ in cols)+')',data)
rows=[dict(r) for r in con.execute(Path('sql/reach_battle_fulfillment_v01.sql').read_text())]
# 独立検証: 正本から成立イベント・最終結果を別々に取得しPythonで分類。
byky=defaultdict(list)
for r in con.execute("""SELECT re.event_id,e.kyoku_id,re.actor_player_id,gpr.team_id,ls.start_year,ss.stage,e.event_order
 FROM raw.reach_event re JOIN raw.event e ON e.id=re.event_id JOIN raw.kyoku k ON k.id=e.kyoku_id
 JOIN raw.game g ON g.id=k.game_id JOIN raw.season_stage ss ON ss.id=g.season_stage_id
 JOIN raw.league_season ls ON ls.id=ss.league_season_id JOIN raw.game_player_result gpr ON gpr.game_id=k.game_id AND gpr.player_id=re.actor_player_id
 WHERE re.is_accepted=1 ORDER BY e.kyoku_id,e.event_order,e.id"""):
 byky[r[1]].append(tuple(r))
end=defaultdict(list)
for r in con.execute("""SELECT e.kyoku_id,e.event_order,e.type,a.actor_player_id,a.target_player_id,a.agari_points FROM raw.event e LEFT JOIN raw.agari_event a ON a.event_id=e.id WHERE e.type IN ('ron','tsumo','ryukyoku')"""):
 if r[0] in byky:end[r[0]].append(tuple(r))
scopes=('all','player','team','season','stage','season_stage','player_season','player_stage','player_season_stage','team_season','team_stage','team_season_stage')
cats=('all','single','two','three','four','multi','multi_first','multi_chase','multi_pos2','multi_pos3','multi_pos4')
names=('reach_count','win_count','ron_count','tsumo_count','deal_in_count','other_win_count','draw_count','agari_points_sum')
expected=defaultdict(Counter);groups=set();ref=set();kyoku_counts=Counter()
for ky,rs in byky.items():
 n=len(rs);assert 1<=n<=4;kyoku_counts[n]+=1
 for pos,(eid,_,p,t,y,s,order) in enumerate(rs,1):
  ev=[x for x in end[ky] if x[1]>order];ron=sum(x[2]=='ron' and x[3]==p for x in ev);tsumo=sum(x[2]=='tsumo' and x[3]==p for x in ev)
  w=ron+tsumo;di=sum(x[2]=='ron' and x[4]==p for x in ev);other=sum(x[2] in ('ron','tsumo') and x[3]!=p for x in ev);dr=sum(x[2]=='ryukyoku' for x in ev)
  pts=sum(x[5] for x in ev if x[3]==p and x[2] in ('ron','tsumo')) if w else None
  ref.add((eid,ky,p,t,y,s,n,pos,w,ron,tsumo,di,other,dr,pts))
  cc=['all',cats[n]]
  if n>=2:cc+=['multi','multi_first' if pos==1 else 'multi_chase']
  if pos>=2:cc+=['multi_pos'+str(pos)]
  vals=(1,w,ron,tsumo,int(di>0),int(other>0),int(dr>0),pts or 0)
  for scope in scopes:
   g=(scope,p if scope.startswith('player') else None,t if scope.startswith('team') else None,y if 'season' in scope else None,s if 'stage' in scope else None)
   groups.add(g)
   for c in cc:expected[g+(c,)].update(dict(zip(names,vals)))
keys=('scope','player_id','team_id','start_year','stage','category')
actual={tuple(r[k] for k in keys):r for r in rows}
total={c:actual[('all',None,None,None,None,c)] for c in cats}
# SQL02全範囲の基本成就率と照合（ゼロリーチ範囲のみSQL03に存在しなくてよい）。
p2={}
for r in read(prev/'reach_basic_metrics.csv'):
 g=tuple(r[k] if k in ('scope','stage') and r[k] else int(r[k]) if r[k] else None for k in keys[:-1])
 p2[g]=r
rates={'fulfillment_pct':('win_count','reach_count'),'ron_pct':('ron_count','reach_count'),'tsumo_pct':('tsumo_count','reach_count'),'deal_in_pct':('deal_in_count','reach_count'),'other_win_pct':('other_win_count','reach_count'),'draw_pct':('draw_count','reach_count')}
checks={'source_exact_raw':set(data)==ref,
'unique_keys':len(actual)==len(rows),
'all_groups_categories':set(actual)=={g+(c,) for g in groups for c in cats},
'independent_counts':all(all(r[k]==expected[g][k] for k in names) for g,r in actual.items()),
'sql02_all_scopes':all(all(actual[g+('all',)][k]==int(p2[g][k]) for k in ('reach_count','win_count','ron_count','tsumo_count')) and actual[g+('single',)]['reach_count']+actual[g+('multi_first',)]['reach_count']==int(p2[g]['first_count']) and actual[g+('multi_chase',)]['reach_count']==int(p2[g]['chase_count']) for g in groups) and all(g in groups or int(r['reach_count'])==0 for g,r in p2.items()),
'exact_partition':all(sum(actual[g+(c,)][k] for c in ('single','two','three','four'))==actual[g+('all',)][k] and sum(actual[g+(c,)][k] for c in ('two','three','four'))==actual[g+('multi',)][k] and sum(actual[g+(c,)][k] for c in ('multi_first','multi_chase'))==actual[g+('multi',)][k] and sum(actual[g+(c,)][k] for c in ('multi_pos2','multi_pos3','multi_pos4'))==actual[g+('multi_chase',)][k] for g in groups for k in names),
'cross_scope_totals':all(sum(r[k] for r in rows if r['scope']==scope and r['category']==c)==total[c][k] for scope in scopes for c in cats for k in names),
'kyoku_vs_player_counts':all(total[cats[n]]['reach_count']==n*kyoku_counts[n] for n in range(1,5)),
'win_partition':all(r['win_count']==r['ron_count']+r['tsumo_count'] and r['win_count']<=r['reach_count'] for r in rows),
'rates':all(all(r[k] is None if r[d]==0 else abs(r[k]-100*r[n]/r[d])<1e-10 for k,(n,d) in rates.items()) and abs(r['occurrence_pct']-100*r['reach_count']/actual[g[:-1]+('all',)]['reach_count'])<1e-10 and (r['avg_agari_points'] is None if not r['win_count'] else abs(r['avg_agari_points']-r['agari_points_sum']/r['win_count'])<1e-10) for g,r in actual.items())}
write(out/'reach_battle_metrics.csv',rows)
rank=[]
for c in cats:
 rs=[r.copy() for r in rows if r['scope']=='player' and r['category']==c and r['reach_count']]
 rs.sort(key=lambda r:(-Fraction(r['win_count'],r['reach_count']),r['player_id']))
 for r in rs:r['fulfillment_rank']=1+sum(Fraction(x['win_count'],x['reach_count'])>Fraction(r['win_count'],r['reach_count']) for x in rs)
 rank.extend(rs)
write(out/'reach_battle_player_ranking.csv',rank)
report={'db_sha256':digest,'source_run':46243720865,'sql02_run':46247287765,'source_csv_sha256':sha(src/'reach_common_detail.csv'),'checks':checks,'scope_rows':len(rows),'scopes':list(scopes),'kyoku_counts':dict(kyoku_counts),'all':{c:{k:r[k] for k in (*names,'occurrence_pct','fulfillment_pct','ron_pct','tsumo_pct','deal_in_pct','draw_pct')} for c,r in total.items()},'multi_top5':[{k:r[k] for k in ('player_name','reach_count','win_count','fulfillment_pct','fulfillment_rank')} for r in rank if r['category']=='multi'][:5],'limitations':['kyoku net independent reconciliation pending in SQL01; not included','pairwise waiting tile comparison reserved for SQL04','deviation scores and permanent storage not performed']}
(out/'validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(report,ensure_ascii=False,indent=2),flush=True)
assert all(checks.values()),checks
