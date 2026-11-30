"""Independent final draw inventory audit for v0.4. Fail closed on non-exhaustive or unresolved final waits."""
import csv,sys,sqlite3,json,hashlib
from pathlib import Path
from collections import Counter,defaultdict
db=Path(sys.argv[1]);out=Path("results/dead-wall-v041");out.mkdir(parents=True,exist_ok=True)
h=hashlib.sha256()
with db.open("rb") as f:
 for b in iter(lambda:f.read(1<<20),b""):h.update(b)
assert h.hexdigest()=="105445b19f7ab829457b47dea49f24b97bc265eaf8aabb987da2379ba7f5c8cf"
con=sqlite3.connect("file:"+str(db.resolve())+"?mode=ro",uri=True);con.row_factory=sqlite3.Row
def q(s):return [dict(r) for r in con.execute(s)]
def write(n,rows):
 if not rows:return
 with (out/n).open("w",encoding="utf-8-sig",newline="") as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def norm(s):
 s=s.strip()
 return "5"+s[1:] if s.startswith("0") else s
def tiles(s):return [norm(t) for t in s.split(",") if t.strip()]
stock={f"{i}{s}":4 for s in "mps" for i in range(1,10)}
stock.update({f"{i}z":4 for i in range(1,8)})
draws=q("SELECT e.kyoku_id,e.id,e.event_order FROM ryukyoku_event r JOIN event e ON e.id=r.event_id WHERE e.type='ryukyoku'")
end={r["kyoku_id"]:r for r in draws};assert len(end)==len(draws)
terminal=q("""SELECT e.kyoku_id,e.id AS event_id,rp.player_id,pts.waiting_tiles,pts.available_tile_count,pts.dora_indicator_tile_count
FROM ryukyoku_event re JOIN event e ON e.id=re.event_id AND e.type='ryukyoku'
JOIN ryukyoku_player rp ON rp.ryukyoku_event_id=re.event_id AND rp.is_tenpai=1
LEFT JOIN player_tenpai_state pts ON pts.event_id=e.id AND pts.player_id=rp.player_id""")
assert len({(r["kyoku_id"],r["player_id"]) for r in terminal})==len(terminal)
used=defaultdict(Counter);indicators=defaultdict(Counter)
for r in con.execute("SELECT e.kyoku_id,e.event_order,h.hand FROM haipai_event h JOIN event e ON e.id=h.event_id"):
 k=r["kyoku_id"]
 if k in end and r["event_order"]<=end[k]["event_order"]:used[k].update(tiles(r["hand"]))
for r in con.execute("SELECT e.kyoku_id,e.event_order,d.tile FROM draw_event d JOIN event e ON e.id=d.event_id"):
 k=r["kyoku_id"]
 if k in end and r["event_order"]<=end[k]["event_order"]:used[k].update([norm(r["tile"])])
for r in con.execute("SELECT e.kyoku_id,e.event_order,d.dora_indicator_tile FROM dora_indicator_event d JOIN event e ON e.id=d.event_id WHERE d.dora_type='omote'"):
 k=r["kyoku_id"]
 if k in end and r["event_order"]<=end[k]["event_order"]:indicators[k].update([norm(r["dora_indicator_tile"])])
reach=set();opened=set()
for table,target in [("reach_event",reach),("chi_event",opened),("pon_event",opened),("daiminkan_event",opened),("shominkan_event",opened)]:
 extra=" WHERE a.is_accepted=1" if table=="reach_event" else ""
 for r in con.execute(f"SELECT e.kyoku_id,e.event_order,a.actor_player_id FROM {table} a JOIN event e ON e.id=a.event_id"+extra):
  k=r["kyoku_id"]
  if k in end and r["event_order"]<=end[k]["event_order"]:target.add((k,r["actor_player_id"]))
hidden={};errors=[]
for k in end:
 a=used[k];b=indicators[k]
 if any(t not in stock for t in a.keys()|b.keys()) or sum(a.values())!=122 or any(a[t]+b[t]>4 for t in stock):
  errors.append({"kyoku_id":k,"reason":"inventory","used":sum(a.values()),"indicators":sum(b.values())})
  continue
 hidden[k]={t:4-a[t]-b[t] for t in stock}
details=[];expected=defaultdict(lambda:[0,0,0,0])
for r in terminal:
 k,p=r["kyoku_id"],r["player_id"];key=k,p
 if k not in hidden or not r["waiting_tiles"]:
  errors.append({"kyoku_id":k,"player_id":p,"reason":"missing terminal state or inventory"});continue
 w=set(tiles(r["waiting_tiles"]))
 if not w<=stock.keys():
  errors.append({"kyoku_id":k,"player_id":p,"reason":"invalid wait tiles"});continue
 n=sum(hidden[k][t] for t in w);i=sum(indicators[k][t] for t in w)
 if n!=r["available_tile_count"] or i!=r["dora_indicator_tile_count"]:
  errors.append({"kyoku_id":k,"player_id":p,"reason":"terminal snapshot mismatch","reconstructed_hidden":n,"db_hidden":r["available_tile_count"],"reconstructed_indicator":i,"db_indicator":r["dora_indicator_tile_count"]})
 status="reach" if key in reach else "open_tenpai" if key in opened else "menzen_dama"
 details.append({"kyoku_id":k,"player_id":p,"tenpai_status":status,"waiting_tiles":",".join(sorted(w)),"dead_wall_wait_tiles":n,"dead_wall_wait_indicators":i})
 for s in ("all",status):
  v=expected[p,s];v[0]+=1;v[1]+=n>0;v[2]+=n;v[3]+=i
sql=Path("sql/dead_wall_confinement_v04_1.sql").read_text()
# Canonical SQL per-event CTE and final aggregation checked separately.
prefix=sql[:sql.index("status_rows AS (")].rstrip().rstrip(",")
per=q(prefix+" SELECT * FROM per_tenpai")
actual={(r["kyoku_id"],r["player_id"]):(r["tenpai_status"],r["dead_wall_wait_tiles"],r["dead_wall_wait_indicators"]) for r in per}
ref={(r["kyoku_id"],r["player_id"]):(r["tenpai_status"],r["dead_wall_wait_tiles"],r["dead_wall_wait_indicators"]) for r in details}
for key in actual.keys()|ref.keys():
 if actual.get(key)!=ref.get(key):errors.append({"kyoku_id":key[0],"player_id":key[1],"reason":"SQL vs terminal inventory","sql":actual.get(key),"independent":ref.get(key)})
# Diagnose historical v0.4 failure without reusing it as current truth.
old=Path("sql/dead_wall_confinement_v04.sql").read_text()
old_prefix=old[:old.index("status_rows AS (")].rstrip().rstrip(",")
old_per=q(old_prefix+" SELECT * FROM per_tenpai")
old_waits=q(old_prefix+" SELECT kyoku_id,player_id,tile FROM final_wait_tiles")
ow=defaultdict(set)
for r in old_waits:ow[r["kyoku_id"],r["player_id"]].add(r["tile"])
old_actual={(r["kyoku_id"],r["player_id"]):(r["tenpai_status"],r["dead_wall_wait_tiles"],r["dead_wall_wait_indicators"]) for r in old_per}
diagnostic=[]
for r in details:
 key=r["kyoku_id"],r["player_id"]
 new=ref[key];prev=old_actual.get(key)
 if new!=prev:
  nw=set(r["waiting_tiles"].split(","));oldw=ow[key]
  old_wait_inventory=sum(hidden[key[0]][t] for t in oldw) if oldw<=stock.keys() else None
  diagnostic.append({"kyoku_id":key[0],"player_id":key[1],"old_waits":",".join(sorted(oldw)),"terminal_waits":r["waiting_tiles"],"old_sql_hidden":prev[1] if prev else None,"old_wait_inventory":old_wait_inventory,"terminal_hidden":new[1],"old_sql_indicators":prev[2] if prev else None,"terminal_indicators":new[2],"wait_set_differs":int(oldw!=nw),"old_count_matches_old_wait_inventory":int(prev is not None and prev[1]==old_wait_inventory)})
write("old_v04_differences.csv",diagnostic)
rows=q(sql)
fields=("final_tenpai_count","dead_wall_confinement_count","dead_wall_wait_tiles","dead_wall_wait_indicators")
agg={(r["player_id"],r["tenpai_status"]):[r[k] for k in fields] for r in rows}
if agg!=expected:errors.append({"reason":"aggregate mismatch"})
summary={}
for s in ("all","reach","menzen_dama","open_tenpai"):
 summary[s]={k:sum(r[k] for r in rows if r["tenpai_status"]==s) for k in fields}
write("dead_wall_detail.csv",details);write("dead_wall_sql_results.csv",rows)
report={"db_sha256":h.hexdigest(),"definition":"v0.4","implementation":"v0.4.1","rounds":len(end),"terminal_tenpai":len(terminal),"sql_detail":len(per),"checks":{"inventory_terminal_and_sql":not errors,"unique_sql":len(actual)==len(per),"all_terminal_rows":len(details)==len(terminal)},"old_v04_diagnostic":{"affected_rows":len(diagnostic),"wait_set_differs":sum(r["wait_set_differs"] for r in diagnostic),"old_count_matches_old_wait_inventory":sum(r["old_count_matches_old_wait_inventory"] for r in diagnostic)},"error_count":len(errors),"errors":errors[:100],"summary":summary}
(out/"validation.json").write_text(json.dumps(report,ensure_ascii=False,indent=2));print(json.dumps(report,ensure_ascii=False),flush=True)
assert all(report["checks"].values()),"dead wall verification failed"
