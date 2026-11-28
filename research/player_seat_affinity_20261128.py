#!/usr/bin/env python3
"""2026-11-28 canonical M-League: all-player initial-seat affinity.
Preserves existing seat SQL and original metric definitions, changes no originals.
"""
from __future__ import annotations
import collections
import csv
import hashlib
import json
import sqlite3
import sys
from pathlib import Path

DB=Path(sys.argv[1]).resolve()
OUT=Path("results/player_seat_affinity_20261128")
OUT.mkdir(parents=True,exist_ok=True)
WIND={"1z":"東家","2z":"南家","3z":"西家","4z":"北家"}
SQL=Path("research/seat_wind_white_black_v01.sql").read_text(encoding="utf-8")

conn=sqlite3.connect(DB.as_uri()+"?mode=ro",uri=True,timeout=90)
conn.row_factory=sqlite3.Row
conn.execute("PRAGMA query_only=ON")
assert conn.execute("PRAGMA quick_check").fetchone()[0]=="ok"
assert {t:conn.execute("SELECT COUNT(*) FROM "+t).fetchone()[0] for t in ("game","kyoku","event")}=={"game":2084,"kyoku":25437,"event":2779703}
assert conn.execute("SELECT MAX(date) FROM game").fetchone()[0]=="2026-11-27"
records=[dict(row) for row in conn.execute(SQL)]
assert len(records)==2084*4
players={r["player_id"]:r["player_name"] for r in records}
assert len(players)==56, len(players)
game_rows=collections.defaultdict(list)
for r in records:
    game_rows[r["game_id"]].append(r)
for game_id,part in game_rows.items():
    assert len(part)==4,game_id
    assert set(r["seat_wind"] for r in part)==set(WIND),game_id
    assert len({r["player_id"] for r in part})==4,game_id
    assert len({r["team_id"] for r in part})==4,game_id
    assert len({r["final_rank"] for r in part})>=2,game_id
    assert all(r["final_rank"] in (1,2,3,4) for r in part)
assert len(game_rows)==2084
def fmt(x,places=4):
    return round(x,places) if x is not None else None
def stats(v):
    n=len(v)
    if not n:
        return {"games":0,"rank1":0,"rank2":0,"rank3":0,"rank4":0,
                "first_pct":None,"top2_pct":None,"last_pct":None,
                "average_rank":None,"total_pt":0,"average_pt":None}
    ranks=collections.Counter(r["final_rank"] for r in v)
    pt=sum(float(r["final_pt"]) for r in v)
    return {"games":n,"rank1":ranks[1],"rank2":ranks[2],
            "rank3":ranks[3],"rank4":ranks[4],
            "first_pct":fmt(100*ranks[1]/n),
            "top2_pct":fmt(100*(ranks[1]+ranks[2])/n),
            "last_pct":fmt(100*ranks[4]/n),
            "average_rank":fmt(sum(r["final_rank"] for r in v)/n),
            "total_pt":fmt(pt,4),"average_pt":fmt(pt/n)}
def columns_write(path,data):
    with path.open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(data[0]))
        w.writeheader();w.writerows(data)
def ranking(rows,key,reverse=False,limit=10):
    valid=[r for r in rows if r[key] is not None]
    return sorted(valid,key=lambda x:(-x[key] if reverse else x[key],-x["games"],x["player_name"]))[:limit]

periods={
"全シーズン通算・全ステージ":[r for r in records],
"今季2026-27・レギュラー":[r for r in records if r["season_start_year"]==2026 and r["stage"]=="regular"],
"昨季2025-26・レギュラー":[r for r in records if r["season_start_year"]==2025 and r["stage"]=="regular"],
}
periods.update({
    f"{year}-{str(year+1)[-2:]}・全ステージ":[r for r in records if r["season_start_year"]==year]
    for year in range(2018,2027)
})
assert len(periods["今季2026-27・レギュラー"])==168*4
assert len(periods["昨季2025-26・レギュラー"])==300*4
all_rows=[]
leaders={}
per_player={}
check={}
for period,items in periods.items():
    byplayer=collections.defaultdict(list)
    for r in items: byplayer[r["player_id"]].append(r)
    period_rows=[]
    for player_id,player_name in sorted(players.items(),key=lambda pair:pair[1]):
        p=byplayer.get(player_id,[])
        full=stats(p)
        for seat_code,seat in WIND.items():
            seat_rows=[r for r in p if r["seat_wind"]==seat_code]
            other_rows=[r for r in p if r["seat_wind"]!=seat_code]
            st=stats(seat_rows)
            other=stats(other_rows)
            row={"period":period,"player_id":player_id,"player_name":player_name,
                 "seat":seat,"seat_code":seat_code,**st,
                 "player_games":full["games"],
                 "player_average_pt":full["average_pt"],
                 "player_average_rank":full["average_rank"],
                 "other_seats_games":other["games"],
                 "other_seats_average_pt":other["average_pt"],
                 "other_seats_average_rank":other["average_rank"],
                 "pt_advantage_vs_other_seats":fmt(st["average_pt"]-other["average_pt"]) if st["games"] and other["games"] else None,
                 "rank_advantage_vs_other_seats":fmt(other["average_rank"]-st["average_rank"]) if st["games"] and other["games"] else None}
            all_rows.append(row);period_rows.append(row)
    assert sum(x["games"] for x in period_rows)==len(items),(period,len(items))
    for seat_code in WIND:
        r=[x for x in period_rows if x["seat_code"]==seat_code]
        assert sum(x["games"] for x in r)==len(items)//4
        assert sum(x["rank1"] for x in r)==sum(y["final_rank"]==1 and y["seat_wind"]==seat_code for y in items)
        assert abs(sum(x["total_pt"] for x in r)-sum(float(y["final_pt"]) for y in items if y["seat_wind"]==seat_code))<.0002
    threshold=20 if period=="全シーズン通算・全ステージ" else (5 if period=="今季2026-27・レギュラー" else 10)
    period_players=[]
    for pid in sorted(byplayer):
        eligible=[r for r in period_rows if r["player_id"]==pid and r["games"]>=threshold]
        if not eligible: continue
        best_pt=sorted(eligible,key=lambda r:(-r["average_pt"],r["average_rank"],-r["games"]))[0]
        worst_pt=sorted(eligible,key=lambda r:(r["average_pt"],-r["average_rank"],-r["games"]))[0]
        best_rank=sorted(eligible,key=lambda r:(r["average_rank"],-r["average_pt"],-r["games"]))[0]
        period_players.append({
            "period":period,"player_id":pid,"player_name":players[pid],
            "player_games":len(byplayer[pid]),
            "qualified_seat_count":len(eligible),
            "min_seat_games":threshold,
            "best_point_seat":best_pt["seat"],
            "best_point_seat_games":best_pt["games"],
            "best_point_seat_average_pt":best_pt["average_pt"],
            "best_point_seat_average_rank":best_pt["average_rank"],
            "best_point_seat_first_pct":best_pt["first_pct"],
            "worst_point_seat":worst_pt["seat"],
            "worst_point_seat_games":worst_pt["games"],
            "worst_point_seat_average_pt":worst_pt["average_pt"],
            "worst_point_seat_average_rank":worst_pt["average_rank"],
            "best_average_rank_seat":best_rank["seat"],
            "best_average_rank_seat_games":best_rank["games"],
            "best_average_rank":best_rank["average_rank"],
            "pt_gap_between_best_and_worst":fmt(best_pt["average_pt"]-worst_pt["average_pt"]) if len(eligible)>=2 else None,
        })
    per_player[period]=sorted(period_players,key=lambda x:x["player_name"])
    leaders[period]={}
    for wind_code,seat in WIND.items():
        subset=[r for r in period_rows if r["seat_code"]==wind_code and r["games"]>=threshold]
        leaders[period][seat]={
            "threshold_n":threshold,
            "qualifying_players":len(subset),
            "top_average_pt":ranking(subset,"average_pt",True,10),
            "top_average_rank":ranking(subset,"average_rank",False,10),
            "top_first_pct":ranking(subset,"first_pct",True,10),
            "bottom_average_pt":ranking(subset,"average_pt",False,5),
        }
    check[period]={"player_game_rows":len(items),"games":len(items)//4,
                   "players_seen":len(byplayer),"all_player_roster":len(players),
                   "qualified_player_count":len(period_players),
                   "seat_min_sample_for_ranking":threshold}
    print("PERIOD_CHECK",json.dumps({"period":period,**check[period]},ensure_ascii=False),flush=True)

columns_write(OUT/"all_player_seat_periods.csv",all_rows)
for tag,period in (("all","全シーズン通算・全ステージ"),("current","今季2026-27・レギュラー")):
    subset=[r for r in all_rows if r["period"]==period]
    columns_write(OUT/f"player_seats_{tag}.csv",subset)
    if per_player[period]:
        columns_write(OUT/f"player_best_worst_{tag}.csv",per_player[period])
    print("PLAYER_BEST_"+tag.upper(),json.dumps(per_player[period],ensure_ascii=False),flush=True)
    for seat in WIND.values():
        rows=leaders[period][seat]
        simple=lambda a:[{k:r[k] for k in ("player_name","games","average_pt","average_rank","first_pct","last_pct","pt_advantage_vs_other_seats")} for r in a[:5]]
        print("SEAT_LEADERS_"+tag.upper(),json.dumps({"seat":seat,"qualified":rows["qualifying_players"],"highest_pt":simple(rows["top_average_pt"]),"best_rank":simple(rows["top_average_rank"]),"lowest_pt":simple(rows["bottom_average_pt"])},ensure_ascii=False),flush=True)
manifest={"status":"success","source_release":"20261128-0102-1b6bd367",
"source_games":2084,"source_kyoku":25437,"source_events":2779703,
"source_last_date":"2026-11-27",
"original_sql":"research/seat_wind_white_black_v01.sql (unchanged)",
"seat_definition":"First East-1 kyoku player_wind; one assigned seat per player per game",
"pt_definition":"game_player_result.league_points + penalty_league_points",
"first_pct_definition":"rank=1 / seat_games; duplicate rank-1 records retained per official DB",
"rank_definition":"mean final rank",
"affinity_definition":"seat average pt minus same player's other three initial seats' average pt; positive is descriptively better",
"qualifier":"all-season rankings n>=20; current-season rankings n>=5; other counts visible; no causal interpretation",
"periods":check,
"leaders":leaders,
"player_best_worst":per_player}
(OUT/"manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print("SEAT_AFFINITY_SUCCESS",json.dumps({"source":manifest["source_release"],"players":len(players),"periods":len(periods),"rows":len(all_rows),"files":[x.name for x in OUT.iterdir()]},ensure_ascii=False),flush=True)
