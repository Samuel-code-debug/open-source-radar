"""Resumable insert-only import. Defaults to dry run; never prints credentials."""
import argparse
import json
import time
from pathlib import Path
from urllib.parse import urlparse
import httpx
from dotenv import dotenv_values

ROOT=Path(__file__).resolve().parents[1]
TABLES=('repositories','snapshots','score_results')

def batches(rows, max_bytes=1500000):
    batch=[]; size=2
    for original in rows:
        row=dict(original)
        for key in ('favorite','manual_category'):
            if key in row: row[key]=bool(row[key])
        length=len(json.dumps(row,ensure_ascii=False).encode('utf-8'))+2
        if length>max_bytes: raise ValueError('A record exceeds the safe import size; no truncation performed')
        if batch and (len(batch)>=25 or size+length>max_bytes):
            yield batch; batch=[];size=2
        batch.append(row);size+=length
    if batch: yield batch

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('export_file',type=Path)
    parser.add_argument('--apply',action='store_true')
    args=parser.parse_args()
    data=json.loads(args.export_file.read_text(encoding='utf-8'))
    if data.get('version')!=1 or set(data.get('tables',{}))!=set(TABLES):
        raise SystemExit('Unsupported export format')
    prepared={name:list(batches(data['tables'][name])) for name in TABLES}
    print('Source records:',{name:len(data['tables'][name]) for name in TABLES})
    print('Batches:',{name:len(prepared[name]) for name in TABLES})
    if not args.apply:
        print('Dry run only. No remote data accessed or changed.');return
    config=dotenv_values(ROOT/'cloud/.dev.vars')
    url=config.get('SUPABASE_URL','').rstrip('/')
    parsed=urlparse(url)
    if parsed.scheme!='https' or not (parsed.hostname or '').endswith('.supabase.co') or parsed.username or parsed.password:
        raise SystemExit('Invalid target project URL')
    key=config.get('SUPABASE_SECRET_KEY','')
    if not key.startswith('sb_secret_'): raise SystemExit('Missing server key')
    with httpx.Client(base_url=url,headers={'apikey':key,'Connection':'close'},timeout=30) as client:
        def rpc(name,body):
            for attempt in range(3):
                try:
                    response=client.post('/rest/v1/rpc/'+name,json=body)
                    if response.status_code<400:return response.json()
                    if response.status_code not in (429,500,502,503,504):
                        raise RuntimeError(f'Import stopped: HTTP {response.status_code}; earlier batches are preserved')
                except httpx.TransportError:
                    pass
                if attempt<2: time.sleep(2**attempt)
            raise RuntimeError('Remote operation failed after 3 attempts; rerun the same export to resume')
        print('Target before:',rpc('radar_health',{}))
        for name in TABLES:
            for i,rows in enumerate(prepared[name],1):
                result=rpc('radar_import',{'p_table':name,'p_rows':rows})
                print(name,i,'inserted:',result['inserted'],flush=True)
        print('Target after:',rpc('radar_health',{}))

if __name__=='__main__':
    try: main()
    except (RuntimeError,ValueError) as exc: raise SystemExit(str(exc))
