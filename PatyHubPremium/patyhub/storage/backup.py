"""Online SQLite snapshot before the first launch of upgraded code."""
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

def snapshot(folder):
    source=Path(folder)/"patyhub.sqlite3"
    if not source.is_file():return None
    dest=source.parent/"backups"
    dest.mkdir(exist_ok=True,mode=0o700)
    target=dest/datetime.now().strftime("antes-3.0-%Y%m%d-%H%M%S-%f.sqlite3")
    with closing(sqlite3.connect(source.as_uri()+"?mode=ro",uri=True)) as original,closing(sqlite3.connect(target)) as backup:
        original.backup(backup)
        if backup.execute("PRAGMA integrity_check").fetchone()!=("ok",):raise RuntimeError("Backup inválido.")
    return target

if __name__=="__main__":
    import sys
    snapshot(Path(sys.argv[1]).resolve())
