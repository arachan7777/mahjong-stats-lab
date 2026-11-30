"""Final implementation cross-check: execute new SQL01 directly and isolate old dead-wall SQL join inflation."""
import csv,json,hashlib,sqlite3,sys
from pathlib import Path
from collections import defaultdict,Counter
db=Path(sys.argv[1]);root=Path(sys.argv[2]);out=Path("results/wall-v10-audit");out.mkdir(parents=True,exist_ok=True)
SHA="105445b19f7ab829457b47dea49f24b97bc265eaf8aabb987da2379ba7f5c8cf"
def sha(p):
 h=hashlib.sha256()
 with p.open("rb") as f:
  for b in iter(lambda:f.read(1<<20),b""):h.update(b)
 return h.hexdigest()
assert sha(db)==SHA
con=sqlite3.connect("file:"+str(db.resolve())+"?mode=ro",uri=True);con.row_factory=sqlite3.Row
def q(s):return [dict(r) for r in con.execute(s)]
def read(p):
 with p.open(encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))
def write(n,rows):
 with (out/n).open("w",encoding="utf-8-sig",newline="") as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def valid(n):
 v=json.loads((root/n/"validation.json").read_text());assert v["db_sha256"]==SHA
 assert v["checks"]=="all passed" or all(v["checks"].values())
 return v
v1=valid("01");v6=valid("06");v4=valid("04");vw=valid("wall");vd=valid("dead")
assert sha(root/"01/reach_common_detail.csv")==v6["source_csv_sha256"]==v4["source_csv_sha256"]
base={int(r["reach_event_id"]):r for r in read(root/"01/reach_common_detail.csv")}
rows=q(Path("sql/reach_common_detail_v02.sql").read_text())
assert len(rows)==len(base)==len({r["reach_event_id"] for r in rows})==22382
def strval(v):return "" if v is None else str(v)
for r in rows:
 b=base[r["reach_event_id"]]
 for k,v in b.items():
  assert strval(r["physical_remaining_reference" if k=="physical_remaining" else k])==v,(r["reach_event_id"],k,v)
 assert r["wall_remaining"]==r["available_tile_count"]
write("reach_common_detail_v02.csv",rows)
# Preserve every prior enriched field with an explicitly renamed historical physical value.
enriched=read(root/"06/reach_enriched_detail.csv")
assert len(enriched)==22382
new={r["reach_event_id"]:r for r in rows}
enriched_out=[]
for e in enriched:
 k=int(e["reach_event_id"]);assert all(e[x]==v for x,v in base[k].items())
 x=dict(e);x["physical_remaining_reference"]=x.pop("physical_remaining");x["wall_remaining"]=x["available_tile_count"];assert int(x["wall_remaining"])<=int(x["visible_remaining"])
 enriched_out.append(x)
write("reach_enriched_detail_v02.csv",enriched_out)
# Preserve all pair observation context while changing only the primary comparison.
pair=read(root/"04/battle_pairs.csv");newpairs=read(root/"wall/battle_wall_pairs.csv")
key=lambda r:(r["kyoku_id"],r["snapshot_event_id"],r["player_id"],r["target_id"])
np={key(r):r for r in newpairs};assert len(np)==len(pair)==10956
pairs=[]
for r in pair:
 n=np[key(r)];assert r["own_unseen"]==n["own_wall"] and r["target_unseen"]==n["target_wall"] and r["unseen_class"]==n["wall_class"]
 x=dict(r);x["own_physical_reference"]=x.pop("own_physical");x["target_physical_reference"]=x.pop("target_physical");x["physical_class_reference"]=x.pop("physical_class");x["own_wall"]=x.pop("own_unseen");x["target_wall"]=x.pop("target_unseen");x["wall_class"]=x.pop("unseen_class");pairs.append(x)
write("battle_pairs_v02.csv",pairs)
print("SQL01 direct full field match and full detail export passed",flush=True)
# Test SQL's ambiguous alias: grouping by d.tile instead of normalized tile creates duplicate groups.
old=Path("sql/dead_wall_confinement_v04.sql").read_text();fix=Path("sql/dead_wall_confinement_v04_1.sql").read_text()
prefix=lambda s:s[:s.index("status_rows AS (")].rstrip().rstrip(",")
part_start=old.index("all_draws AS MATERIALIZED (");part_end=old.index("visible_dora AS MATERIALIZED (");part=old[part_start:part_end]
assert part.count("GROUP BY e.kyoku_id,tile")==1
corrected=old[:part_start]+part.replace("GROUP BY e.kyoku_id,tile","GROUP BY e.kyoku_id,2")+old[part_end:]
def detail(s):return {(r["kyoku_id"],r["player_id"]):(r["tenpai_status"],r["dead_wall_wait_tiles"],r["dead_wall_wait_indicators"]) for r in q(prefix(s)+" SELECT * FROM per_tenpai")}
a=detail(old);b=detail(fix);c=detail(corrected);assert len(a)==len(b)==len(c)==8183
dups=q(prefix(old)+" SELECT kyoku_id,tile,COUNT(*) AS normalized_group_count FROM all_draws GROUP BY kyoku_id,tile HAVING COUNT(*)>1")
dupk={(r["kyoku_id"],r["tile"]) for r in dups}
waits=defaultdict(set)
for r in q(prefix(old)+" SELECT kyoku_id,player_id,tile FROM final_wait_tiles"):waits[r["kyoku_id"],r["player_id"]].add(r["tile"])
affected={k for k in a if a[k]!=b[k]}
examples=[{"kyoku_id":k[0],"player_id":k[1],"duplicate_wait_tiles":",".join(sorted(t for t in waits[k] if (k[0],t) in dupk)),"old":a[k][1],"corrected_group_by":c[k][1],"terminal":b[k][1]} for k in sorted(affected)]
write("duplicate_normalized_draw_groups.csv",dups);write("affected_dead_wall_rows.csv",examples)
checks={"sql01_direct_full_fields":True,"full_enriched_and_pair_coverage":True,"group_by_fix_matches_terminal_all":c==b,"all_838_affected_have_duplicate_normalized_wait":len(affected)==838 and all(r["duplicate_wait_tiles"] for r in examples)}
report={"db_sha256":SHA,"checks":checks,"reach_rows":len(rows),"pair_rows":len(pairs),"dead_wall_rows":len(b),"affected_dead_wall_rows":len(affected),"duplicate_normalized_draw_groups":len(dups),"remaining_group_by_fix_differences":sum(c.get(k)!=b.get(k) for k in c.keys()|b.keys()),"root_cause":"GROUP BY e.kyoku_id,tile in all_draws resolves tile to input d.tile instead of normalized output alias; the duplicate normalized join overcounts waits if both normal and red five were drawn."}
(out/"validation.json").write_text(json.dumps(report,ensure_ascii=False,indent=2));print(json.dumps(report,ensure_ascii=False),flush=True);assert all(checks.values()),checks
