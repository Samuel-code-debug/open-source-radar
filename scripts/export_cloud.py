"""Export application records only. Never export tokens, caches or process configuration."""
import json
import sqlite3
from pathlib import Path
from datetime import datetime,timezone

ROOT=Path(__file__).resolve().parents[1]
TABLES=('repositories','snapshots','score_results')

def export(source, target):
    with sqlite3.connect(f'file:{source.as_posix()}?mode=ro',uri=True) as conn:
        conn.row_factory=sqlite3.Row
        conn.execute('BEGIN')
        result={'version':1,'exported_at':datetime.now(timezone.utc).isoformat(),'tables':{}}
        for table in TABLES:
            rows=[]
            for row in conn.execute(f'SELECT * FROM {table}'):
                item=dict(row)
                for key in ('data','result'):
                    if key in item: item[key]=json.loads(item[key])
                rows.append(item)
            result['tables'][table]=rows
    target.parent.mkdir(parents=True,exist_ok=True)
    with target.open('x',encoding='utf-8') as f: json.dump(result,f,ensure_ascii=False)
    return {k:len(v) for k,v in result['tables'].items()}

if __name__=='__main__':
    target=ROOT/'backups'/('cloud-export-'+datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')+'.json')
    print(export(ROOT/'data/radar.db',target))
    print(target)
