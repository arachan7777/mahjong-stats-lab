import csv,hashlib,json,sqlite3,sys
from collections import Counter,defaultdict
from pathlib import Path
from fractions import Fraction
db,src,prev=map(Path,sys.argv[1:4])
out=Path('results/reach05');out.mkdir(parents=True,exist_ok=True)
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):
 with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def write(p,rows):
 with p.open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
digest=sha(db);assert digest=='105445b19f7ab829457b47dea49f24b97bc265eaf8aabb987da2379ba7f5c8cf'
v1=json.loads((src/'validation.json').read_text());v3=json.loads((prev/'validation.json').read_text())
assert v1['db_sha256']==v3['db_sha256']==digest and all(v1['checks'].values()) and all(v3['checks'].values())
assert sha(src/'reach_common_detail.csv')==v3['source_csv_sha256']
cols=('reach_event_id','kyoku_id','player_id','team_id','start_year','stage','available_tile_count','dora_indicator_tile_count','physical_remaining','own_win','own_ron','own_tsumo','deal_in_count','other_win_count','draw_count','own_agari_points')
data=[tuple(r[k] if k=='stage' else int(r[k]) if r[k] else None for k in cols) for r in read(src/'reach_common_detail.csv')]
assert len(data)==len({r[0] for r in data})==22382
con=sqlite3.connect(':memory:',uri=True);con.row_factory=sqlite3.Row
con.execute('ATTACH DATABASE ? AS raw',(db.resolve().as_uri()+'?mode=ro',))
con.execute('CREATE TABLE reach_detail('+','.join(k+(' TEXT' if k=='stage' else ' INTEGER')+(' PRIMARY KEY' if k=='reach_event_id' else '') for k in cols)+',UNIQUE(kyoku_id,player_id))')
con.executemany('INSERT INTO reach_detail VALUES ('+','.join('?' for _ in cols)+')',data)
rows=[dict(r) for r in con.execute(Path('sql/reach_quasi_empty_v01.sql').read_text())]
# 独立照合：固定版の成立リーチと宣言直後の聴牌状態を直接抽出。
raw=sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True);raw.row_factory=sqlite3.Row
direct=list(raw.execute("""SELECT r.event_id,e.kyoku_id,r.actor_player_id,gpr.team_id,ls.start_year,ss.stage,pts.available_tile_count,pts.dora_indicator_tile_count
 FROM reach_event r JOIN event e ON e.id=r.event_id JOIN event d ON d.kyoku_id=e.kyoku_id AND d.event_order=e.event_order+1
 JOIN discard_event de ON de.event_id=d.id AND de.actor_player_id=r.actor_player_id AND de.is_reach_declaration=1
 JOIN player_tenpai_state pts ON pts.event_id=d.id AND pts.player_id=r.actor_player_id AND pts.is_actor=1
 JOIN kyoku k ON k.id=e.kyoku_id JOIN game g ON g.id=k.game_id JOIN season_stage ss ON ss.id=g.season_stage_id JOIN league_season ls ON ls.id=ss.league_season_id
 JOIN game_player_result gpr ON gpr.game_id=g.id AND gpr.player_id=r.actor_player_id WHERE r.is_accepted=1"""))
terminal=defaultdict(list)
for r in raw.execute("SELECT e.kyoku_id,e.type,a.actor_player_id,a.target_player_id,a.agari_points FROM event e LEFT JOIN agari_event a ON a.event_id=e.id WHERE e.type IN ('ron','tsumo','ryukyoku')"):
 terminal[r[0]].append(tuple(r))
scopes=('all','player','team','season','stage','season_stage','player_season','player_stage','player_season_stage','team_season','team_stage','team_season_stage')
cats=['all','zero','one','two_plus','one_indicator_only','one_unseen']+sorted({'exact_'+str(r[6]+r[7]) for r in direct if r[6]+r[7]>=2})
names=('reach_count','win_count','ron_count','tsumo_count','deal_in_count','other_win_count','draw_count','agari_points_sum')
expected=defaultdict(Counter);groups=set();ref=set()
for eid,ky,p,t,y,s,u,d in direct:
 n=u+d;ev=terminal[ky]
 ron=sum(x[1]=='ron' and x[2]==p for x in ev);tsumo=sum(x[1]=='tsumo' and x[2]==p for x in ev)
 w=ron+tsumo;di=sum(x[1]=='ron' and x[3]==p for x in ev);other=sum(x[1] in ('ron','tsumo') and x[2]!=p for x in ev);dr=sum(x[1]=='ryukyoku' for x in ev)
 pts=sum(x[4] for x in ev if x[1] in ('ron','tsumo') and x[2]==p) if w else None
 ref.add((eid,ky,p,t,y,s,u,d,n,w,ron,tsumo,di,other,dr,pts))
 cc=['all','zero' if n==0 else 'one' if n==1 else 'two_plus']
 if n==1:cc+=['one_indicator_only' if u==0 else 'one_unseen']
 if n>=2:cc+=['exact_'+str(n)]
 vals=(1,w,ron,tsumo,int(di>0),int(other>0),int(dr>0),pts or 0)
 for scope in scopes:
  g=(scope,p if scope.startswith('player') else None,t if scope.startswith('team') else None,y if 'season' in scope else None,s if 'stage' in scope else None)
  groups.add(g)
  for c in cc:expected[g+(c,)].update(dict(zip(names,vals)))
keys=('scope','player_id','team_id','start_year','stage','category')
actual={tuple(r[k] for k in keys):r for r in rows}
total={c:actual[('all',None,None,None,None,c)] for c in cats}
existing={r['player_id']:dict(r) for r in raw.execute(Path('sql/pure_empty_reach_v02.sql').read_text())}
existing_win={r['player_id']:dict(r) for r in raw.execute(Path('sql/junkara_reach_agari_v01.sql').read_text())}
rates={'fulfillment_pct':('win_count','reach_count'),'ron_pct':('ron_count','reach_count'),'tsumo_pct':('tsumo_count','reach_count'),'deal_in_pct':('deal_in_count','reach_count'),'other_win_pct':('other_win_count','reach_count'),'draw_pct':('draw_count','reach_count')}
checks={'source_exact_raw':len(direct)==len(ref)==len(data) and set(data)==ref,
'unique_keys':len(actual)==len(rows),
'all_groups_categories':set(actual)=={g+(c,) for g in groups for c in cats},
'independent_counts':all(all(r[k]==expected[g][k] for k in names) for g,r in actual.items()),
'sql01_baseline':(total['all']['reach_count'],total['all']['win_count'],total['zero']['reach_count'],total['one']['reach_count'])==(22382,10651,1094,3563),
'partition':all(sum(actual[g+(c,)][k] for c in ('zero','one','two_plus'))==actual[g+('all',)][k] and sum(actual[g+(c,)][k] for c in ('one_indicator_only','one_unseen'))==actual[g+('one',)][k] and sum(actual[g+(c,)][k] for c in cats if c.startswith('exact_'))==actual[g+('two_plus',)][k] for g in groups for k in names),
'cross_scope_totals':all(sum(r[k] for r in rows if r['scope']==scope and r['category']==c)==total[c][k] for scope in scopes for c in cats for k in names),
'existing_13_13B':all(actual[('player',p,None,None,None,'all')]['reach_count']==r['accepted_reach_count'] and actual[('player',p,None,None,None,'zero')]['reach_count']==r['pure_empty_reach_count'] and actual[('player',p,None,None,None,'zero')]['ron_count']==existing_win.get(p,{}).get('junkara_reach_ron_count',0) for p,r in existing.items()),
'zero_no_tsumo':total['zero']['tsumo_count']==0 and total['one_indicator_only']['tsumo_count']==0,
'rates':all(r['win_count']==r['ron_count']+r['tsumo_count'] and all(r[k] is None if r[d]==0 else abs(r[k]-100*r[n]/r[d])<1e-10 for k,(n,d) in rates.items()) and abs(r['occurrence_pct']-100*r['reach_count']/actual[g[:-1]+('all',)]['reach_count'])<1e-10 and (r['avg_agari_points'] is None if not r['win_count'] else abs(r['avg_agari_points']-r['agari_points_sum']/r['win_count'])<1e-10) for g,r in actual.items())}
write(out/'reach_quasi_empty_metrics.csv',rows)
ranking=[]
for metric,num,den in [('occurrence','reach_count',None),('fulfillment','win_count','reach_count')]:
 rs=[r.copy() for r in rows if r['scope']=='player' and r['category']=='one' and (r['reach_count'] or metric=='occurrence')]
 for r in rs:r['ranking_metric']=metric;r['ranking_denominator']=r[den] if den else actual[('player',r['player_id'],None,None,None,'all')]['reach_count'];r['ranking_numerator']=r[num]
 f=lambda r:Fraction(r['ranking_numerator'],r['ranking_denominator'])
 rs.sort(key=lambda r:(-f(r),r['player_id']))
 for r in rs:r['rank']=1+sum(f(x)>f(r) for x in rs)
 ranking.extend(rs)
write(out/'reach_quasi_empty_player_ranking.csv',ranking)
report={'db_sha256':digest,'source_run':46243720865,'source_csv_sha256':sha(src/'reach_common_detail.csv'),'checks':checks,'scope_rows':len(rows),'categories':cats,'all':{c:{k:r[k] for k in (*names,'occurrence_pct','fulfillment_pct','ron_pct','tsumo_pct','deal_in_pct','draw_pct','avg_agari_points')} for c,r in total.items()},'top5':{m:[{k:r[k] for k in ('player_name','ranking_numerator','ranking_denominator','rank')} for r in ranking if r['ranking_metric']==m][:5] for m in ('occurrence','fulfillment')},'limitations':['one_indicator_only is included in one under approved physical definition; this is a reference subdivision','kyoku net reconciliation pending','deviation scores and permanent storage pending']}
(out/'validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(report,ensure_ascii=False,indent=2),flush=True)
assert all(checks.values()),checks
