"""Use SQLite's online backup API instead of copying a database with pending WAL."""
import sqlite3
from pathlib import Path
from datetime import datetime, timezone
root=Path(__file__).resolve().parents[1]
folder=root/'backups'; folder.mkdir(exist_ok=True)
target=folder/('radar-'+datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')+'.db')
with sqlite3.connect(root/'data/radar.db') as source, sqlite3.connect(target) as destination:
    source.backup(destination)
print(target)
