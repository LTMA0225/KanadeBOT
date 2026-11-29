from __future__ import annotations

import sqlite3
import zipfile
from datetime import datetime
from pathlib import Path

from .config import DATA_DIR


def create_backup(data_dir: Path | None = None, dest_dir: Path | None = None) -> Path:
    """Create a crash-consistent SQLite backup plus a small log/archive.

    Uses SQLite's online backup API instead of copying the main DB file while
    WAL/SHM may be active.
    """
    data = Path(data_dir or DATA_DIR)
    target = Path(dest_dir or data / "backups")
    target.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    archive = target / f"kanade_{stamp}.zip"
    tmp = target / f".kanade_{stamp}.db"
    db = data / "kanade.db"
    if db.exists():
        src = sqlite3.connect(db)
        dst = sqlite3.connect(tmp)
        try:
            with dst:
                src.backup(dst)
        finally:
            dst.close()
            src.close()
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
        if tmp.exists():
            z.write(tmp, "data/kanade.db")
        log = data / "logs" / "kanade.log"
        if log.exists():
            z.write(log, "data/logs/kanade.log")
        z.writestr("BACKUP_INFO.txt", f"Kanade Core backup\ncreated={datetime.now().isoformat()}\n")
    if tmp.exists():
        tmp.unlink()
    return archive
