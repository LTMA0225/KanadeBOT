import os
import sqlite3
from pathlib import Path

root = Path(__file__).resolve().parent.parent
data_dir = Path(os.environ.get("KANADE_DATA", str(root / "data")))
db_path = data_dir / "kanade.db"

if not db_path.exists():
    print(f"Database not found: {db_path}")
    raise SystemExit(1)

con = sqlite3.connect(str(db_path))
print("live", con.execute("PRAGMA quick_check").fetchone())
print("live tables", [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")])
con.close()
