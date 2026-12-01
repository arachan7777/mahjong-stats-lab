import sqlite3,sys,csv,json,hashlib
from pathlib import Path
from collections import Counter
p=Path(sys.argv[1]);h=hashlib.sha256()
with p.open('rb') as f:
 for b in iter(lambda:f.read(1<<20),b''):h.update(b)
assert h.hexdigest()=='105445b19f7ab829457b47dea49f24b97bc265eaf8aabb987da2379ba7f5c8cf'
c=sqlite3.connect('file:'+str(p.resolve())+'?mode=ro',uri=True);c.row_factory=sqlite3.Row
sql=Path('dramatic_original.sql').read_text()
out=Path('results/dramatic');out.mkdir(parents=True,exist_ok=True)
def write(name,rows):
 rows=[dict(r) for r in rows];assert rows
 with (out/name).open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
 return rows
a=write('original_player.csv',c.execute(sql))
b=write('original_detail.csv',c.execute(sql[:sql.index('SELECT p.id AS player_id,p.name AS player_name,')]+ 'SELECT * FROM reach_outcomes;'))
assert len(b)==len({r['reach_event_id'] for r in b})==22382
d=write('public_dora.csv',c.execute("""SELECT e.kyoku_id,e.event_order,di.dora_tile,di.dora_type FROM dora_indicator_event di JOIN event e ON e.id=di.event_id WHERE di.dora_type='omote' ORDER BY e.kyoku_id,e.event_order"""))
assert sum(x['accepted_reach_count'] for x in a)==len(b)
assert sum(x['dramatic_reach_count'] for x in a)==sum(x['is_dramatic_reach'] for x in b)
assert sum(x['dramatic_agari_count'] for x in a)==sum(x['is_dramatic_reach']*x['own_agari'] for x in b)
(out/'validation.json').write_text(json.dumps({'db_sha256':h.hexdigest(),'sql_sha256':hashlib.sha256(sql.encode()).hexdigest(),'rows':len(b),'dora_rows':len(d),'players':len(a),'dramatic':sum(x['is_dramatic_reach'] for x in b),'wins':sum(x['is_dramatic_reach']*x['own_agari'] for x in b),'checks':{'original_sql':True,'unique_reaches':True,'detail_aggregate':True}},indent=2))
print((out/'validation.json').read_text(),flush=True)
