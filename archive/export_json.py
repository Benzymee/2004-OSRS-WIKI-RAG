#!/usr/bin/env python3
"""Export the 2004scape archive to plain JSON files, for tools that cannot read SQLite.

    python export_json.py --out json

Writes one file per table plus an `index.json` summary. The output is data derived
from the Lost City content repository; no assets are included.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path

HERE = Path(__file__).resolve().parent
DB = HERE / "2004scape_content.sqlite3"

TABLES = {
    "items": "SELECT * FROM items ORDER BY id",
    "npcs": "SELECT * FROM npcs ORDER BY id",
    "objects": "SELECT * FROM objects ORDER BY id",
    "shops": "SELECT * FROM shops ORDER BY id",
    "shop_stock": "SELECT * FROM shop_stock ORDER BY shop, position",
    "drops": "SELECT * FROM drops ORDER BY npc, threshold",
    "equip_requirements": "SELECT * FROM equip_requirements ORDER BY item, level",
    "quests": "SELECT * FROM quests ORDER BY id",
    "quest_stages": "SELECT * FROM quest_stages ORDER BY quest, value",
}


def main() -> int:
    ap = argparse.ArgumentParser(description="Export the archive to JSON")
    ap.add_argument("--out", type=Path, default=HERE / "json")
    ap.add_argument("--db", type=Path, default=DB)
    args = ap.parse_args()

    con = sqlite3.connect(args.db)
    con.row_factory = sqlite3.Row
    args.out.mkdir(parents=True, exist_ok=True)

    summary = {}
    for table, sql in TABLES.items():
        rows = [dict(r) for r in con.execute(sql)]
        path = args.out / f"{table}.json"
        path.write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        summary[table] = len(rows)
        print(f"{path.name}: {len(rows)} rows")

    meta = dict(con.execute("SELECT key, value FROM meta").fetchall())
    (args.out / "index.json").write_text(
        json.dumps({"meta": meta, "tables": summary}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    con.close()
    print(f"index.json written to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
