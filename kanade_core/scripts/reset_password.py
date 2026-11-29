"""Explicit local-only dashboard password reset.

Usage:
    python scripts/reset_password.py --password "new-password"
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import DB_PATH
from app.db import Database
from app.security import hash_password


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--password", required=True)
    args = parser.parse_args()
    if len(args.password) < 6:
        raise SystemExit("password must be at least 6 characters")
    db = Database(DB_PATH)
    db.init()
    settings = db.get_settings()
    settings["dashboard"]["password_hash"] = hash_password(args.password)
    db.save_settings(settings)
    db.close()
    print("dashboard password updated")


if __name__ == "__main__":
    main()
