import sqlite3
from datetime import datetime
from pathlib import Path


def backup_sqlite(source, folder, keep=14, now=None):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    stamp = (now or datetime.now()).strftime("%Y%m%d-%H%M%S")
    target = folder / f"hydrohomie-{stamp}.sqlite3"
    src = sqlite3.connect(str(source))
    dst = sqlite3.connect(str(target))
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    for old in sorted(folder.glob("hydrohomie-*.sqlite3"))[:-max(keep, 1)]:
        old.unlink()
    return target