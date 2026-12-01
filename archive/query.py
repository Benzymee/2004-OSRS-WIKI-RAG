#!/usr/bin/env python3
"""Query the 2004scape archive database.

Examples:
    python query.py stats
    python query.py search "rune scimitar"
    python query.py item "Rune platebody" --wiki
    python query.py npc "Lesser demon" --json
    python query.py shop dragon
    python query.py quest mm

`--wiki` adds the matching 2004-era wiki page and a short excerpt, so one lookup
returns both the server fact and the prose.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DB = HERE / "2004scape_content.sqlite3"


def connect(path: Path = DB) -> sqlite3.Connection:
    if not path.is_file():
        raise SystemExit(f"archive database missing: {path.name} (build it with extract_content.py)")
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    return con


def _find(con, table: str, name: str, limit: int = 5) -> list[sqlite3.Row]:
    exact = con.execute(
        f"SELECT id, name FROM {table} WHERE id = ? COLLATE NOCASE OR name = ? COLLATE NOCASE",
        (name, name),
    ).fetchall()
    if exact:
        return exact[:limit]
    return con.execute(
        f"SELECT id, name FROM {table} WHERE name LIKE ? OR id LIKE ? ORDER BY length(id) LIMIT ?",
        (f"%{name}%", f"%{name}%", limit),
    ).fetchall()


# ---------------------------------------------------------------------------
# record builders
# ---------------------------------------------------------------------------

def item_record(con, item_id: str) -> dict | None:
    row = con.execute("SELECT * FROM items WHERE id = ? COLLATE NOCASE", (item_id,)).fetchone()
    if not row:
        return None
    reqs = [dict(skill=r["skill"], level=r["level"], quest_gate=r["quest_gate"]) for r in con.execute(
        "SELECT skill, level, quest_gate FROM equip_requirements WHERE item = ? COLLATE NOCASE",
        (row["id"],))]
    dropped_by = [r["npc"] for r in con.execute(
        "SELECT npc FROM drops WHERE item = ? COLLATE NOCASE GROUP BY npc ORDER BY npc LIMIT 12",
        (row["id"],))]
    return {
        "kind": "item",
        "id": row["id"],
        "name": row["name"],
        "description": row["description"],
        "cost": row["cost"],
        "members": bool(row["members"]),
        "stackable": bool(row["stackable"]),
        "tradeable": None if row["tradeable"] is None else bool(row["tradeable"]),
        "wear_slot": row["wearpos"],
        "weight": row["weight"],
        "options": row["ops"],
        "requirements": reqs,
        "dropped_by": dropped_by,
    }


def npc_record(con, npc_id: str) -> dict | None:
    row = con.execute("SELECT * FROM npcs WHERE id = ? COLLATE NOCASE", (npc_id,)).fetchone()
    if not row:
        return None
    drops = []
    for d in con.execute(
        "SELECT item, quantity, threshold, denominator, piece FROM drops WHERE npc = ? COLLATE NOCASE "
        "ORDER BY threshold", (row["id"],)):
        if d["piece"] and d["denominator"]:
            chance = {"numerator": d["piece"], "denominator": d["denominator"],
                      "text": f"{d['piece']}/{d['denominator']}"}
        else:
            chance = {"numerator": None, "denominator": None, "text": "always"}
        drops.append({"item": d["item"], "quantity": d["quantity"], "chance": chance})
    level = row["visible_level"]
    return {
        "kind": "npc",
        "id": row["id"],
        "name": row["name"],
        "description": row["description"],
        "combat_level": None if level in (None, "", "hide") else level,
        "options": row["ops"],
        "drops": drops,
    }


def object_record(con, object_id: str) -> dict | None:
    row = con.execute("SELECT * FROM objects WHERE id = ? COLLATE NOCASE", (object_id,)).fetchone()
    if not row:
        return None
    return {
        "kind": "object",
        "id": row["id"],
        "name": row["name"],
        "description": row["description"],
        "size": row["size"],
        "options": row["ops"],
    }


def shop_record(con, shop_id: str) -> dict | None:
    row = con.execute("SELECT * FROM shops WHERE id = ? COLLATE NOCASE", (shop_id,)).fetchone()
    if not row:
        return None
    stock = [{"item": s["item"], "quantity": s["quantity"], "price": s["price"]} for s in con.execute(
        "SELECT item, quantity, price FROM shop_stock WHERE shop = ? ORDER BY position", (row["id"],))]
    return {"kind": "shop", "id": row["id"], "size": row["size"],
            "restock": row["restock"], "stock": stock}


def quest_record(con, quest_id: str) -> dict | None:
    row = con.execute("SELECT * FROM quests WHERE id = ? COLLATE NOCASE", (quest_id,)).fetchone()
    if not row:
        return None
    stages = [{"value": s["value"], "stage": s["stage"], "constant": s["constant"]}
              for s in con.execute(
                  "SELECT constant, value, stage FROM quest_stages WHERE quest = ? ORDER BY value, stage",
                  (row["id"],))]
    return {"kind": "quest", "id": row["id"], "name": row["name"],
            "varps": row["varps"], "scripts": row["scripts"], "stages": stages}


BUILDERS = {
    "item": (item_record, "items"),
    "npc": (npc_record, "npcs"),
    "object": (object_record, "objects"),
    "shop": (shop_record, "shops"),
    "quest": (quest_record, "quests"),
}


def build(con, kind: str, name: str, limit: int = 5) -> list[dict]:
    builder, table = BUILDERS[kind]
    out = []
    for row in _find(con, table, name, limit):
        rec = builder(con, row["id"])
        if rec:
            out.append(rec)
    return out


def attach_wiki(records: list[dict]) -> list[dict]:
    try:
        import wikilink
    except ImportError:
        return records
    if not wikilink.available():
        return records
    for rec in records:
        link = wikilink.page(rec.get("name") or rec["id"]) or wikilink.page(rec["id"])
        if link:
            rec["wiki"] = link
    return records


# ---------------------------------------------------------------------------
# text rendering
# ---------------------------------------------------------------------------

def render(rec: dict) -> None:
    kind = rec["kind"]
    if kind == "item":
        print(f"{rec['name']}  [{rec['id']}]")
        if rec["description"]:
            print(f"  {rec['description']}")
        facts = []
        if rec["cost"]:
            facts.append(f"cost {rec['cost']} gp")
        facts.append("members" if rec["members"] else "free to play")
        if rec["stackable"]:
            facts.append("stackable")
        if rec["tradeable"] is False:
            facts.append("untradeable")
        if rec["wear_slot"]:
            facts.append(f"slot {rec['wear_slot']}")
        if rec["weight"]:
            facts.append(f"weight {rec['weight']}")
        print("  " + ", ".join(facts))
        if rec["options"]:
            print(f"  options: {rec['options']}")
        for req in rec["requirements"]:
            gate = f" after {req['quest_gate'].title()}" if req["quest_gate"] else ""
            print(f"  requires {req['skill']} {req['level']}{gate}")
        if rec["dropped_by"]:
            print("  dropped by: " + ", ".join(rec["dropped_by"]))
    elif kind == "npc":
        level = f"level {rec['combat_level']}" if rec["combat_level"] else "no level shown"
        print(f"{rec['name'] or rec['id']}  [{rec['id']}]  ({level})")
        if rec["description"]:
            print(f"  {rec['description']}")
        if rec["options"]:
            print(f"  options: {rec['options']}")
        if rec["drops"]:
            print("  drops:")
            for d in rec["drops"]:
                print(f"    {d['item']:<28} x{d['quantity']:<4} {d['chance']['text']}")
    elif kind == "object":
        print(f"{rec['name']}  [{rec['id']}]")
        if rec["description"]:
            print(f"  {rec['description']}")
        if rec["size"]:
            print(f"  size {rec['size']}")
        if rec["options"]:
            print(f"  options: {rec['options']}")
    elif kind == "shop":
        print(f"{rec['id']}  (size {rec['size']}, restock {rec['restock']})")
        for s in rec["stock"]:
            print(f"  {s['item']:<28} x{s['quantity']:<4} {s['price']} gp")
    elif kind == "quest":
        label = f"{rec['name']} [{rec['id']}]" if rec["name"] else rec["id"]
        print(f"{label}  ({rec['scripts']} scripts)")
        if rec["varps"]:
            print(f"  varps: {rec['varps']}")
        for s in rec["stages"]:
            print(f"    {s['value']:>3}  {s['stage']:<26} {s['constant']}")
    if rec.get("wiki"):
        print(f"  wiki: {rec['wiki']['title']}")
        if rec["wiki"]["excerpt"]:
            print(f"    {rec['wiki']['excerpt']}")


def to_text(rec: dict) -> str:
    """Render one record as text, for callers that are not the CLI."""
    import contextlib
    import io
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        render(rec)
    return buf.getvalue()


def cmd_stats(con, args) -> None:
    meta = dict(con.execute("SELECT key, value FROM meta").fetchall())
    if args.json:
        print(json.dumps(meta, indent=2))
        return
    print(f"Source        : {meta.get('source', '?')}")
    print(f"Edition       : {meta.get('edition', '?')}")
    print(f"Content commit: {meta.get('commit') or 'unknown'}")
    print()
    for key in ("items", "npcs", "objects", "shops", "shop_stock", "drops",
                "equip_requirements", "quests", "quest_stages"):
        print(f"{key:<20}{meta.get(key, '0')}")


def cmd_search(con, args) -> None:
    rows = con.execute(
        "SELECT kind, id, name, snippet(search, 3, '[', ']', ' ... ', 12) AS s, bm25(search) AS score "
        "FROM search WHERE search MATCH ? ORDER BY bm25(search) LIMIT ?",
        (args.name, args.limit),
    ).fetchall()
    if args.json:
        print(json.dumps([dict(r) for r in rows], indent=2))
        return
    if not rows:
        print("no matches")
        return
    for r in rows:
        print(f"{r['kind']:<7} {r['name'] or r['id']}  ({r['id']})")
        if r["s"]:
            print(f"        {r['s']}")


def cmd_lookup(con, args) -> None:
    records = build(con, args.command, args.name, args.limit)
    if args.wiki:
        records = attach_wiki(records)
    if not records:
        if args.json:
            print(json.dumps({"error": f"no {args.command} found", "query": args.name}))
        else:
            print(f"no {args.command} found")
        return
    if args.json:
        print(json.dumps(records if len(records) > 1 else records[0], indent=2))
        return
    for i, rec in enumerate(records):
        if i:
            print()
        render(rec)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Query the 2004scape archive")
    sub = ap.add_subparsers(dest="command", required=True)

    st = sub.add_parser("stats")
    st.add_argument("--json", action="store_true")

    se = sub.add_parser("search")
    se.add_argument("name")
    se.add_argument("--limit", type=int, default=10)
    se.add_argument("--json", action="store_true")

    for name in ("item", "npc", "object", "shop", "quest"):
        p = sub.add_parser(name)
        p.add_argument("name")
        p.add_argument("--limit", type=int, default=1 if name != "shop" else 5)
        p.add_argument("--wiki", action="store_true", help="add the matching era wiki page")
        p.add_argument("--json", action="store_true")

    args = ap.parse_args(argv)
    con = connect()

    if args.command == "stats":
        cmd_stats(con, args)
    elif args.command == "search":
        cmd_search(con, args)
    else:
        cmd_lookup(con, args)

    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
