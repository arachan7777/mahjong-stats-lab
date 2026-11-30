import sqlite3,csv,sys,hashlib,json
from pathlib import Path
from collections import Counter
db=Path(sys.argv[1]); h=hashlib.sha256()
with db.open("rb") as f:
 for b in iter(lambda:f.read(1<<20),b""):h.update(b)
assert h.hexdigest()=="105445b19f7ab829457b47dea49f24b97bc265eaf8aabb987da2379ba7f5c8cf"
con=sqlite3.connect("file:"+str(db.resolve())+"?mode=ro",uri=True);con.row_factory=sqlite3.Row
rows=[dict(r) for r in con.execute("""SELECT e.kyoku_id,rp.player_id,k.game_id,ls.start_year,ss.stage,gpr.team_id,p.name player_name,t.name team_name
FROM ryukyoku_event re JOIN event e ON e.id=re.event_id AND e.type='ryukyoku'
JOIN ryukyoku_player rp ON rp.ryukyoku_event_id=e.id AND rp.is_tenpai=1
JOIN kyoku k ON k.id=e.kyoku_id JOIN game g ON g.id=k.game_id
JOIN season_stage ss ON ss.id=g.season_stage_id JOIN league_season ls ON ls.id=ss.league_season_id
JOIN game_player_result gpr ON gpr.game_id=g.id AND gpr.player_id=rp.player_id
JOIN player p ON p.id=rp.player_id JOIN team t ON t.id=gpr.team_id""")]
assert len(rows)==len({(r['kyoku_id'],r['player_id']) for r in rows})==8183
out=Path("results/dead-wall-ranking-context");out.mkdir(parents=True,exist_ok=True)
with (out/"context.csv").open("w",encoding="utf-8-sig",newline="") as f:
 w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
(out/"validation.json").write_text(json.dumps({"db_sha256":h.hexdigest(),"rows":len(rows),"checks":{"unique":True,"coverage":True},"source":"ryukyoku final tenpai, game_player_result team at game date"},indent=2))
print("PASS",len(rows),flush=True)
