from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from app.config import DATA_DIR, DB_PATH  # noqa: E402
from app.db import Database  # noqa: E402
from app.migrate import import_astrbot  # noqa: E402


def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    db = Database(DB_PATH)
    db.init()
    settings = db.get_settings()
    summary = import_astrbot(db, settings, force="--force" in sys.argv[1:])
    db.close()
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
