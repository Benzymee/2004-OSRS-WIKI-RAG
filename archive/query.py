#!/usr/bin/env python3
"""Query the 2004scape archive database.

Examples:
    python query.py stats
    python query.py search "rune scimitar"
    python query.py item "Rune scimitar"
    python query.py npc "Lesser demon"
    python query.py object "Furnace"
    python query.py drops "Lesser demon"
    python query.py shop "Varrock swordshop"
    python query.py quest dragon

Database defaults to 2004scape_content.sqlite3 next to this script.
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

DB = Path(__file__).with_name("2004scape_content.sqlite3")


def connect() -> sqlite3.Connection:
    if not DB.is_file():
        raise SystemExit(f"archive database missing: {DB.name} (build it with extract_content.py)")
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con


def one(con, sql, args):
    return con.execute(sql, args).fetchall()


def cmd_stats(con, _args) -> None:
    meta = dict(con.execute("SELECT key, value FROM meta").fetchall())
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
        (args.text, args.limit),
    ).fetchall()
    if not rows:
        print("no matches")
        return
    for r in rows:
        label = r["name"] or r["id"]
        print(f"{r['kind']:<7} {label}  ({r['id']})")
        if r["s"]:
            print(f"        {r['s']}")


def print_item(con, item_id: str) -> None:
    row = con.execute("SELECT * FROM items WHERE id = ? COLLATE NOCASE", (item_id,)).fetchone()
    if not row:
        return
    print(f"{row['name']}  [{row['id']}]")
    if row["description"]:
        print(f"  {row['description']}")
    facts = []
    if row["cost"]:
        facts.append(f"cost {row['cost']} gp")
    facts.append("members" if row["members"] else "free to play")
    if row["stackable"]:
        facts.append("stackable")
    if row["tradeable"]:
        facts.append("tradeable")
    if row["wearpos"]:
        facts.append(f"slot {row['wearpos']}")
    if row["weight"]:
        facts.append(f"weight {row['weight']}")
    print("  " + ", ".join(facts))
    if row["ops"]:
        print(f"  options: {row['ops']}")

    reqs = con.execute(
        "SELECT skill, level, quest_gate FROM equip_requirements WHERE item = ? COLLATE NOCASE",
        (row["id"],),
    ).fetchall()
    for req in reqs:
        gate = f" after {req['quest_gate'].title()}" if req["quest_gate"] else ""
        print(f"  requires {req['skill']} {req['level']}{gate}")

    drop = con.execute(
        "SELECT npc FROM drops WHERE item = ? COLLATE NOCASE GROUP BY npc LIMIT 8", (row["id"],)
    ).fetchall()
    if drop:
        print("  dropped by: " + ", ".join(d["npc"] for d in drop))


def print_npc(con, npc_id: str) -> None:
    row = con.execute("SELECT * FROM npcs WHERE id = ? COLLATE NOCASE", (npc_id,)).fetchone()
    if not row:
        return
    level = f"level {row['visible_level']}" if row["visible_level"] and row["visible_level"] != "hide" else "no level shown"
    print(f"{row['name'] or row['id']}  [{row['id']}]  ({level})")
    if row["description"]:
        print(f"  {row['description']}")
    if row["ops"]:
        print(f"  options: {row['ops']}")
    drops = con.execute(
        "SELECT item, quantity, threshold, denominator, piece FROM drops "
        "WHERE npc = ? COLLATE NOCASE ORDER BY threshold", (row["id"],),
    ).fetchall()
    if drops:
        print("  drops:")
        for d in drops:
            if d["piece"] and d["denominator"]:
                rate = f"{d['piece']}/{d['denominator']}"
            else:
                rate = "always"
            print(f"    {d['item']:<28} x{d['quantity']:<4} {rate}")


def print_object(con, obj_id: str) -> None:
    row = con.execute("SELECT * FROM objects WHERE id = ? COLLATE NOCASE", (obj_id,)).fetchone()
    if not row:
        return
    print(f"{row['name']}  [{row['id']}]")
    if row["description"]:
        print(f"  {row['description']}")
    if row["size"]:
        print(f"  size {row['size']}")
    if row["ops"]:
        print(f"  options: {row['ops']}")


def cmd_item(con, args) -> None:
    rows = lookup(con, "items", args.name)
    if not rows:
        print("no item found")
        return
    for r in rows:
        print_item(con, r["id"])


def cmd_npc(con, args) -> None:
    rows = lookup(con, "npcs", args.name)
    if not rows:
        print("no npc found")
        return
    for r in rows:
        print_npc(con, r["id"])


def cmd_object(con, args) -> None:
    rows = lookup(con, "objects", args.name)
    if not rows:
        print("no object found")
        return
    for r in rows:
        print_object(con, r["id"])


def lookup(con, table: str, name: str, limit: int = 5):
    exact = con.execute(
        f"SELECT id, name FROM {table} WHERE id = ? COLLATE NOCASE OR name = ? COLLATE NOCASE",
        (name, name),
    ).fetchall()
    if exact:
        return exact[:limit]
    return con.execute(
        f"SELECT id, name FROM {table} WHERE name LIKE ? OR id LIKE ? LIMIT ?",
        (f"%{name}%", f"%{name}%", limit),
    ).fetchall()


def cmd_drops(con, args) -> None:
    rows = lookup(con, "npcs", args.name, 1)
    if not rows:
        print("no npc found")
        return
    print_npc(con, rows[0]["id"])


def cmd_shop(con, args) -> None:
    rows = con.execute(
        "SELECT * FROM shops WHERE id = ? COLLATE NOCASE OR id LIKE ? LIMIT 5",
        (args.name, f"%{args.name}%"),
    ).fetchall()
    if not rows:
        print("no shop found")
        return
    for shop in rows:
        print(f"{shop['id']}  (size {shop['size']}, restock {shop['restock']})")
        stock = con.execute(
            "SELECT item, quantity, price FROM shop_stock WHERE shop = ? ORDER BY position",
            (shop["id"],),
        ).fetchall()
        for s in stock:
            print(f"  {s['item']:<28} x{s['quantity']:<4} {s['price']} gp")


def cmd_quest(con, args) -> None:
    rows = con.execute(
        "SELECT * FROM quests WHERE id = ? COLLATE NOCASE OR id LIKE ? LIMIT 5",
        (args.name, f"%{args.name}%"),
    ).fetchall()
    if not rows:
        print("no quest found")
        return
    for quest in rows:
        label = f"{quest['name']} [{quest['id']}]" if quest["name"] else quest["id"]
        print(f"{label}  ({quest['scripts']} scripts)")
        if quest["varps"]:
            print(f"  varps: {quest['varps']}")
        stages = con.execute(
            "SELECT constant, value, stage FROM quest_stages WHERE quest = ? ORDER BY value, stage",
            (quest["id"],),
        ).fetchall()
        for s in stages:
            print(f"    {s['value']:>3}  {s['stage']:<26} {s['constant']}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Query the 2004scape archive")
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser("stats")
    s = sub.add_parser("search")
    s.add_argument("text")
    s.add_argument("--limit", type=int, default=10)
    for name in ("item", "npc", "object", "drops", "shop", "quest"):
        p = sub.add_parser(name)
        p.add_argument("name")
    args = ap.parse_args(argv)

    con = connect()
    handlers = {
        "stats": cmd_stats, "search": cmd_search, "item": cmd_item, "npc": cmd_npc,
        "object": cmd_object, "drops": cmd_drops, "shop": cmd_shop, "quest": cmd_quest,
    }
    handlers[args.command](con, args)
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
