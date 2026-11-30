import csv,json,sqlite3,hashlib,sys
from pathlib import Path
from collections import defaultdict
db=Path(sys.argv[1]);root=Path(sys.argv[2]);out=Path("results/wall-v10");out.mkdir(parents=True,exist_ok=True)
SHA="105445b19f7ab829457b47dea49f24b97bc265eaf8aabb987da2379ba7f5c8cf"
def sha(p):
 h=hashlib.sha256()
 with p.open("rb") as f:
  for b in iter(lambda:f.read(1<<20),b""):h.update(b)
 return h.hexdigest()
def read(p):
 with p.open(encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))
def write(name,rows):
 with (out/name).open("w",encoding="utf-8-sig",newline="") as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def load(n):
 v=json.loads((root/n/"validation.json").read_text());assert v["db_sha256"]==SHA
 assert v["checks"]=="all passed" or all(v["checks"].values()),n
 return v
assert sha(db)==SHA
v1=load("01");v4=load("04");v6=load("06");v9=load("09")
assert sha(root/"01/reach_common_detail.csv")==v4["source_csv_sha256"]==v6["source_csv_sha256"]
def index(rows):
 d={int(r["reach_event_id"]):r for r in rows};assert len(d)==len(rows)==22382;return d
B=index(read(root/"01/reach_common_detail.csv"));E=index(read(root/"06/reach_enriched_detail.csv"));H=index(read(root/"09/public_red_detail.csv"))
assert B.keys()==E.keys()==H.keys()
ints="reach_event_id kyoku_id player_id team_id start_year reach_position reach_count_in_kyoku tile_type_count visible_remaining available_tile_count dora_indicator_tile_count physical_remaining applicable riichi_only own_win own_ron own_tsumo deal_in_count other_win_count draw_count own_agari_points".split()
raw=sqlite3.connect("file:"+str(db.resolve())+"?mode=ro",uri=True);raw.row_factory=sqlite3.Row
assert {r[0] for r in raw.execute("SELECT event_id FROM reach_event WHERE is_accepted=1")}==B.keys()
D=[]
for i,b in B.items():
 e=E[i];h=H[i];assert all(e[k]==v for k,v in b.items()),i
 for k in ("player_id","kyoku_id","team_id","start_year","stage","own_win","own_ron","own_tsumo","deal_in_count","draw_count","own_agari_points","reach_position","reach_count_in_kyoku","physical_remaining","visible_remaining"):assert h[k]==e[k],(i,k)
 r={k:int(e[k]) if e[k]!="" else None for k in ints}
 r.update(stage=e["stage"],waiting_type=e["waiting_type"],player_name=e["player_name"],team_name=e["team_name"],tier=h["public_red_tier"],wall_remaining=r["available_tile_count"])
 r["physical_remaining_reference"]=r.pop("physical_remaining")
 assert r["applicable"]==1 and 0<=r["wall_remaining"]<=r["visible_remaining"] and r["physical_remaining_reference"]==r["wall_remaining"]+r["dora_indicator_tile_count"]
 z=raw.execute("SELECT available_tile_count,dora_indicator_tile_count,waiting_type,tile_type_count FROM player_tenpai_state WHERE event_id=? AND player_id=? AND is_actor=1",(int(b["declaration_event_id"]),r["player_id"])).fetchall()
 assert len(z)==1 and tuple(z[0])==(r["wall_remaining"],r["dora_indicator_tile_count"],r["waiting_type"],r["tile_type_count"]),i
 assert r["own_win"]==r["own_ron"]+r["own_tsumo"] and (r["wall_remaining"]!=0 or r["own_tsumo"]==0)
 D.append(r)
assert sum(r["own_win"] for r in D)==10651
write("reach_common_wall_detail.csv",D);print("SQL01 direct state check passed",flush=True)
P=read(root/"04/battle_pairs.csv");S=read(root/"04/snapshot_audit.csv")
snap={(int(r["kyoku_id"]),int(r["snapshot_event_id"]),int(r["player_id"])):r for r in S}
assert len(snap)==len(S)==14384
def sign(x):return (x>0)-(x<0)
labels={}
for p in P:
 k=sign(int(p["own_unseen"])-int(p["target_unseen"]))
 assert k not in labels or labels[k]==p["unseen_class"];labels[k]=p["unseen_class"]
assert set(labels)=={-1,0,1} and len(set(labels.values()))==3
Q=[]
for p in P:
 assert p["applicable"]=="1"
 a=snap[int(p["kyoku_id"]),int(p["snapshot_event_id"]),int(p["player_id"])]
 b=snap[int(p["kyoku_id"]),int(p["snapshot_event_id"]),int(p["target_id"])]
 for x,prefix in ((a,"own"),(b,"target")):
  assert x["applicable"]=="1" and int(x["unseen_wall"])==int(x["db_available"])==int(p[prefix+"_unseen"])
  assert int(x["visible"])==int(p[prefix+"_visible"]) and 0<=int(x["db_available"])<=int(x["visible"])
  assert int(x["physical"])==int(x["db_available"])+int(x["db_dora"])
 q={k:int(p[k]) for k in "kyoku_id snapshot_event_id player_id target_id team_id start_year new_pair applicable own_win own_ron own_tsumo deal_in draw own_visible target_visible".split()}
 q.update(stage=p["stage"],own_wall=int(a["db_available"]),target_wall=int(b["db_available"]))
 q["wall_class"]=labels[sign(q["own_wall"]-q["target_wall"])];q["visible_class"]=labels[sign(q["own_visible"]-q["target_visible"])]
 assert q["wall_class"]==p["unseen_class"] and q["visible_class"]==p["visible_class"];Q.append(q)
assert len(Q)==10956 and sum(q["new_pair"] for q in Q)==10266
by={(q["kyoku_id"],q["snapshot_event_id"],q["player_id"],q["target_id"]):q for q in Q};assert len(by)==len(Q)
for q in Q:
 t=by[q["kyoku_id"],q["snapshot_event_id"],q["target_id"],q["player_id"]];assert q["own_wall"]==t["target_wall"] and q["target_wall"]==t["own_wall"]
write("battle_wall_pairs.csv",Q)
con=sqlite3.connect(":memory:");con.row_factory=sqlite3.Row;con.execute("ATTACH DATABASE ? AS raw",("file:"+str(db.resolve())+"?mode=ro",))
def table(name,rows):
 cols=list(rows[0]);con.execute("CREATE TABLE "+name+"("+",".join(k+" "+("TEXT" if isinstance(rows[0][k],str) else "INTEGER") for k in cols)+")")
 con.executemany("INSERT INTO "+name+" VALUES ("+",".join("?" for k in cols)+")",([r[k] for k in cols] for r in rows))
table("reach_detail",D);table("battle_pairs",Q)
scopes=("all","player","team","season","stage","season_stage","player_season","player_stage","player_season_stage","team_season","team_stage","team_season_stage")
def groups(r):
 for s in scopes:yield(s,r["player_id"] if s.startswith("player") else None,r["team_id"] if s.startswith("team") else None,r["start_year"] if "season" in s else None,r["stage"] if "stage" in s else None)
keys=("scope","player_id","team_id","start_year","stage")
names=("reach_count","win_count","ron_count","tsumo_count","deal_in_count","other_win_count","draw_count","agari_points_sum")
pairnames=("pair_count","win_count","ron_count","tsumo_count","deal_in_count","draw_count")
bad={"単騎":"tanki","シャンポン":"shanpon","カンチャン":"kanchan","ペンチャン":"penchan"}
def cats(r,k):
 w=r["wall_remaining"];v=r["visible_remaining"];pos=r["reach_position"];shape=r["waiting_type"];t=str(r["tile_type_count"]) if r["tile_type_count"]<=2 else "3+";o="first" if pos==1 else "chase";n=r["reach_count_in_kyoku"]
 if k=="05":return ["all","zero" if w==0 else "one" if w==1 else "two_plus"]+(["exact_"+str(w)] if w>=2 else [])
 if k=="07":
  c=["all"]+(["first"] if pos==1 else [])+(["first_bad"] if pos==1 and shape in bad else [])
  if pos==1 and shape in bad and v>=1:
   c+=["pure","pure_zero" if w==0 else "pure_one" if w==1 else "pure_two_plus","pure_"+bad[shape],"pure_visible_"+{1:"one",2:"two",3:"three"}.get(v,"four_plus")]
   if r["riichi_only"]:c+=["pure_riichi_only"]+(["pure_garakuta"] if v<=3 else [])+(["pure_super_garakuta"] if v<=2 else [])
   if n>=2:c+=["pure_multi"]
  return c
 if k=="08":return [("all","all"),("shape",shape),("tile_types",t),("shape_wall",f"{shape}:{w}"),("shape_visible",f"{shape}:{v}"),("shape_order",f"{shape}:{o}"),("order_wall",f"{o}:{w}"),("order_visible",f"{o}:{v}"),("tile_types_wall",f"{t}:{w}"),("tile_types_visible",f"{t}:{v}"),("shape_types",f"{shape}:{t}")]
 tier=r["tier"];return ["all","not_high"] if tier=="not_high" else ["all","high",tier,"high_first" if pos==1 else "high_chase","high_zero" if w==0 else "high_one" if w==1 else "high_two_plus"]+(["high_multi"] if n>=2 else [])
def check(k,path):
 rows=[dict(r) for r in con.execute(Path(path).read_text())];pair=k=="04";fields=pairnames if pair else names
 expected=defaultdict(lambda:[0]*len(fields))
 for r in ([q for q in Q if q["new_pair"]] if pair else D):
  v=(1,r["own_win"],r["own_ron"],r["own_tsumo"],r["deal_in"],r["draw"]) if pair else (1,r["own_win"],r["own_ron"],r["own_tsumo"],int(r["deal_in_count"]>0),int(r["other_win_count"]>0),int(r["draw_count"]>0),r["own_agari_points"] or 0)
  c=[("visible",r["visible_class"]),("wall",r["wall_class"]),("combined",r["visible_class"]+"_"+r["wall_class"])] if pair else cats(r,k)
  for g in groups(r):
   for cat in c:
    a=expected[g+(cat if isinstance(cat,tuple) else (cat,))]
    for j,x in enumerate(v):a[j]+=x
 actual={}
 for r in rows:
  key=tuple(r[x] for x in keys)+((r["axis"],r["class"]) if pair else (r["axis"],r["category"]) if k=="08" else (r["category"],))
  assert key not in actual;actual[key]=[r[x] for x in fields]
  assert actual[key]==expected.get(key,[0]*len(fields)),(k,key,actual[key],expected.get(key))
 assert set(expected)<=set(actual)
 if k in ("04","08"):assert set(expected)==set(actual)
 write("sql"+k+"_metrics.csv",rows);print("verified",k,len(rows),flush=True);return rows
summary={}
for k,n in (("04","battle_wait_compare"),("05","quasi_empty"),("07","pure_garakuta"),("08","wait_shape"),("09","high_value")):
 rows=check(k,"sql/reach_"+n+"_v02.sql")
 summary[k]=[r for r in rows if r["scope"]=="all"]
 if k=="05":empty=rows
byplayer={r["player_id"]:r for r in empty if r["scope"]=="player" and r["category"]=="zero"}
r13=list(raw.execute(Path("sql/pure_empty_reach_v03.sql").read_text()));assert {r["player_id"] for r in r13}==byplayer.keys()
for r in r13:assert r["pure_empty_reach_count"]==byplayer[r["player_id"]]["reach_count"]
r13b=list(raw.execute(Path("sql/junkara_reach_agari_v02.sql").read_text()));assert {r["player_id"] for r in r13b}=={p for p,r in byplayer.items() if r["reach_count"]}
for r in r13b:
 x=byplayer[r["player_id"]];assert (r["junkara_reach_count"],r["junkara_reach_ron_count"],r["junkara_reach_tsumo_count"])==(x["reach_count"],x["ron_count"],0)
report={"db_sha256":SHA,"common_definition":"v1.0","source_runs":[46243720865,46249997834,46250810395,46270630957],"checks":{"source_keys_and_states":True,"pair_snapshots_and_reciprocity":True,"independent_12_scope_counts":True,"standalone_13_13B":True,"zero_no_tsumo":True},"summary":summary,"limitations":["SQL11/11B verification is separate","ranking and production assets not yet approved","score and hand-shape definitions unchanged; old artifacts retained"]}
(out/"validation.json").write_text(json.dumps(report,ensure_ascii=False,indent=2));print("WALL_V10_PASS",flush=True)
