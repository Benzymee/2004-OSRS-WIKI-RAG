#!/usr/bin/env python3
"""Build a grounded 2004scape archive database from the Lost City content repository.

Everything is derived from the content repo itself (configs, drop tables, shop
inventories, quest constants), so the facts match the server revision rather than
a modern wiki.

Usage:
    python extract_content.py --content /path/to/Content --out 2004scape_content.sqlite3

Only Python's standard library is used.
"""
from __future__ import annotations

import argparse
import re
import sqlite3
import subprocess
import sys
from pathlib import Path

SCHEMA = """
CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);

CREATE TABLE items(
    id TEXT PRIMARY KEY,
    name TEXT,
    description TEXT,
    cost INTEGER,
    members INTEGER,
    stackable INTEGER,
    tradeable INTEGER,
    wearpos TEXT,
    weight TEXT,
    ops TEXT,
    source TEXT
);

CREATE TABLE npcs(
    id TEXT PRIMARY KEY,
    name TEXT,
    description TEXT,
    visible_level TEXT,
    ops TEXT,
    source TEXT
);

CREATE TABLE objects(
    id TEXT PRIMARY KEY,
    name TEXT,
    description TEXT,
    size TEXT,
    ops TEXT,
    source TEXT
);

CREATE TABLE drops(
    npc TEXT,
    item TEXT,
    quantity TEXT,
    threshold INTEGER,
    denominator INTEGER,
    piece INTEGER,
    source TEXT
);

CREATE TABLE shops(
    id TEXT PRIMARY KEY,
    size TEXT,
    restock TEXT,
    stock_all TEXT
);

CREATE TABLE shop_stock(
    shop TEXT,
    position INTEGER,
    item TEXT,
    quantity TEXT,
    price TEXT
);

CREATE TABLE equip_requirements(
    item TEXT,
    skill TEXT,
    level INTEGER,
    quest_gate TEXT,
    source TEXT
);

CREATE TABLE quests(
    id TEXT PRIMARY KEY,
    name TEXT,
    varps TEXT,
    scripts INTEGER
);

CREATE TABLE quest_stages(
    quest TEXT,
    constant TEXT,
    value INTEGER,
    stage TEXT
);

CREATE VIRTUAL TABLE search USING fts5(
    kind, id, name, body, source UNINDEXED, tokenize='porter'
);
"""

COMMENT = re.compile(r"(^|\s)//.*$")
SECTION = re.compile(r"^\[([^\]]+)\]\s*$")
KV = re.compile(r"^([A-Za-z0-9_.\-]+)\s*=\s*(.*)$")


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def parse_config(path: Path) -> list[tuple[str, dict[str, str]]]:
    """Parse one config file into (section, key/value) blocks.

    Repeated sections merge, later keys win; that mirrors how the content build
    treats partial redefinitions spread across files.
    """
    blocks: list[tuple[str, dict[str, str]]] = []
    current: dict[str, str] | None = None
    for raw in read_text(path).splitlines():
        line = COMMENT.sub("", raw).strip()
        if not line:
            continue
        m = SECTION.match(line)
        if m:
            current = {}
            blocks.append((m.group(1), current))
            continue
        if current is None:
            continue
        kv = KV.match(line)
        if kv:
            current[kv.group(1)] = kv.group(2).strip()
    return blocks


def merge_blocks(paths: list[Path]) -> dict[str, dict[str, str]]:
    merged: dict[str, dict[str, str]] = {}
    for path in paths:
        for name, block in parse_config(path):
            merged.setdefault(name, {}).update(block)
    return merged


def ops_of(block: dict[str, str]) -> str:
    out = []
    for i in range(1, 6):
        value = block.get(f"op{i}")
        if value and value.lower() != "null":
            out.append(f"{i}:{value}")
    return " | ".join(out)


def tri(block: dict[str, str], key: str) -> int | None:
    """True/False when the config states it, None when it falls back to a default."""
    value = block.get(key)
    if value is None:
        return None
    return 1 if value.strip().lower() in {"yes", "true", "1"} else 0


def yes(block: dict[str, str], key: str) -> int:
    return 1 if str(block.get(key, "")).strip().lower() in {"yes", "true", "1"} else 0


def to_int(value: str | None) -> int | None:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def rel(path: Path, root: Path) -> str:
    try:
        return str(path.relative_to(root)).replace("\\", "/")
    except ValueError:
        return path.name


# ---------------------------------------------------------------------------
# drops
# ---------------------------------------------------------------------------

DROP_RANDOM = re.compile(r"random\(\s*(\d+)\s*\)")
DROP_CHAIN = re.compile(
    r"((?:else\s+)?)if\s*\(\s*\$random\s*<\s*(\d+)\s*\)\s*\{(.*?)\}",
    re.S,
)
DROP_CALL = re.compile(r"obj_add\s*\(\s*npc_coord\s*,(.*?)\)\s*;", re.S)
DROP_DEFAULT = re.compile(r"obj_add\(\s*npc_coord\s*,\s*npc_param\(")


def split_args(text: str) -> list[str]:
    """Split a RuneScript argument list on top-level commas."""
    args, depth, current = [], 0, ""
    for ch in text:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == "," and depth == 0:
            args.append(current.strip())
            current = ""
            continue
        current += ch
    if current.strip():
        args.append(current.strip())
    return args


def parse_drop_file(path: Path, root: Path) -> list[tuple]:
    """Extract drop rows with branch probabilities.

    Thresholds in a single if/else-if chain are cumulative against ``random(N)``,
    so the chance for one branch is the gap to the previous threshold.
    """
    text = read_text(path)
    rows: list[tuple] = []
    header = re.search(r"^\[([A-Za-z0-9_]+)(?:,([A-Za-z0-9_]+))?\]", text, re.M)
    npc = (header.group(2) or header.group(1)) if header else path.stem

    denom_match = DROP_RANDOM.search(text)
    denom = int(denom_match.group(1)) if denom_match else 128
    source = rel(path, root)

    previous = 0
    for chain in DROP_CHAIN.finditer(text):
        is_else = bool(chain.group(1).strip())
        threshold = int(chain.group(2))
        if not is_else:
            previous = 0
        body = chain.group(3)
        piece = threshold - previous
        previous = threshold
        for call in DROP_CALL.finditer(body):
            args = split_args(call.group(1))
            item = args[0].strip() if args else ""
            quantity = args[1].strip() if len(args) > 1 else "1"
            if quantity.startswith("^"):
                quantity = "1"
            if not item:
                continue
            rows.append((npc, item, quantity, threshold, denom, piece, source))

    if DROP_DEFAULT.search(text) and not any(r[5] for r in rows if r[0] == npc):
        rows.append((npc, "config default drop", "1", None, denom, None, source))
    return rows



# ---------------------------------------------------------------------------
# level requirements
# ---------------------------------------------------------------------------

LEVEL_REQ = re.compile(r"\[opheld2,([A-Za-z0-9_]+)\]\s*@levelrequire_([a-z_]+)\((\d+)")

SKILLS = {
    "attack", "defence", "strength", "hitpoints", "ranged", "prayer", "magic",
    "cooking", "woodcutting", "fletching", "fishing", "firemaking", "crafting",
    "smithing", "mining", "herblore", "agility", "thieving", "slayer",
    "farming", "runecraft", "construction",
}


def split_requirement(proc: str) -> tuple[str | None, str | None]:
    """'dragon_slayer_quest_defence' -> ('dragon slayer', 'Defence')."""
    tokens = proc.split("_")
    skill = tokens[-1] if tokens and tokens[-1] in SKILLS else None
    gate_tokens = tokens[:-1] if skill else tokens
    if "quest" in gate_tokens:
        gate_tokens = gate_tokens[: gate_tokens.index("quest")]
    gate = " ".join(gate_tokens).strip() or None
    return (skill.capitalize() if skill else None), gate


def parse_level_requirements(path: Path, root: Path) -> list[tuple]:
    rows = []
    for m in LEVEL_REQ.finditer(read_text(path)):
        skill, gate = split_requirement(m.group(2))
        rows.append((m.group(1), skill or m.group(2), int(m.group(3)), gate, rel(path, root)))
    return rows



# ---------------------------------------------------------------------------
# quests
# ---------------------------------------------------------------------------

QUEST_CONST = re.compile(r"^\^([a-z0-9_]+)_([a-z0-9_]+)\s*=\s*(\d+)\s*$", re.M)


def parse_quest(folder: Path, root: Path) -> tuple[tuple, list[tuple]]:
    quest_id = folder.name.split("_", 1)[1] if folder.name.startswith("quest_") else folder.name
    varps = sorted({p.stem for p in folder.rglob("*.varp")})
    scripts = len(list(folder.rglob("*.rs2")))
    stages = []
    for const in folder.rglob("*.constant"):
        for m in QUEST_CONST.finditer(read_text(const)):
            namespace, stage, value = m.group(1), m.group(2), int(m.group(3))
            if namespace.startswith("quest_"):
                namespace = namespace[len("quest_"):]
            stages.append((quest_id, f"^{m.group(1)}_{m.group(2)}", value, stage.replace("_", " ")))
    rows = sorted(set(stages), key=lambda r: (r[2], r[3]))
    return (quest_id, " | ".join(varps), scripts), rows


# ---------------------------------------------------------------------------
# build
# ---------------------------------------------------------------------------

def build(content: Path, out: Path) -> None:
    scripts = content / "scripts"
    if not scripts.is_dir():
        raise SystemExit(f"not a content repository: {content}")

    if out.exists():
        out.unlink()

    con = sqlite3.connect(out)
    con.executescript(SCHEMA)

    def add_config(ext: str, kind: str, handler) -> int:
        count = 0
        paths = sorted(scripts.rglob(f"*{ext}"))
        for section, block in merge_blocks(paths).items():
            row = handler(section, block)
            if row:
                con.execute(row[0], row[1])
                count += 1
        return count

    def item_row(section, block):
        if not block.get("name"):
            return None
        return (
            "INSERT OR REPLACE INTO items VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (section, block.get("name"), block.get("desc"), to_int(block.get("cost")),
             yes(block, "members"), yes(block, "stackable"), tri(block, "tradeable"),
             block.get("wearpos"), block.get("weight"), ops_of(block), "config"),
        )

    def npc_row(section, block):
        return (
            "INSERT OR REPLACE INTO npcs VALUES (?,?,?,?,?,?)",
            (section, block.get("name"), block.get("desc"), block.get("vislevel"),
             ops_of(block), "config"),
        )

    def object_row(section, block):
        if not block.get("name"):
            return None
        return (
            "INSERT OR REPLACE INTO objects VALUES (?,?,?,?,?,?)",
            (section, block.get("name"), block.get("desc"), block.get("size"),
             ops_of(block), "config"),
        )

    items = add_config(".obj", "item", item_row)
    npcs = add_config(".npc", "npc", npc_row)
    objects = add_config(".loc", "object", object_row)

    drop_rows = []
    for path in sorted((scripts / "drop tables").rglob("*.rs2")):
        drop_rows.extend(parse_drop_file(path, content))
    con.executemany("INSERT INTO drops VALUES (?,?,?,?,?,?,?)", drop_rows)

    shop_count = 0
    stock_rows = []
    for section, block in merge_blocks(sorted(scripts.rglob("*.inv"))).items():
        stock = [(k, v) for k, v in block.items() if re.fullmatch(r"stock\d+", k)]
        if not stock:
            continue
        shop_count += 1
        con.execute("INSERT OR REPLACE INTO shops VALUES (?,?,?,?)",
                    (section, block.get("size"), block.get("restock"), block.get("allstock")))
        for key, value in sorted(stock, key=lambda kv: int(kv[0][5:])):
            parts = [p.strip() for p in value.split(",")]
            stock_rows.append((section, int(key[5:]),
                               parts[0] if parts else value,
                               parts[1] if len(parts) > 1 else "",
                               parts[2] if len(parts) > 2 else ""))
    con.executemany("INSERT INTO shop_stock VALUES (?,?,?,?,?)", stock_rows)

    req_rows = []
    for path in sorted((scripts / "levelrequire").rglob("*.rs2")):
        req_rows.extend(parse_level_requirements(path, content))
    con.executemany("INSERT INTO equip_requirements VALUES (?,?,?,?,?)", req_rows)

    # display names come from the quest list interface, keyed by the same ids
    quest_names: dict[str, str] = {}
    for section, block in merge_blocks([scripts / "player" / "interfaces" / "questlist.if"]).items():
        if block.get("text"):
            quest_names[section] = block["text"]

    quest_rows, stage_rows = [], []
    for folder in sorted((scripts / "quests").glob("quest_*")):
        if folder.is_dir():
            (quest_id, varps, n_scripts), stages = parse_quest(folder, content)
            quest_rows.append((quest_id, quest_names.get(quest_id), varps, n_scripts))
            stage_rows.extend(stages)
    con.executemany("INSERT INTO quests VALUES (?,?,?,?)", quest_rows)
    con.executemany("INSERT INTO quest_stages VALUES (?,?,?,?)", stage_rows)

    # free-text index
    for row in con.execute("SELECT id, name, description, ops FROM items"):
        con.execute("INSERT INTO search VALUES ('item',?,?,?,?)",
                    (row[0], row[1], f"{row[1] or ''} {row[2] or ''} {row[3] or ''}", "items"))
    for row in con.execute("SELECT id, name, description, ops FROM npcs"):
        con.execute("INSERT INTO search VALUES ('npc',?,?,?,?)",
                    (row[0], row[1], f"{row[1] or ''} {row[2] or ''} {row[3] or ''}", "npcs"))
    for row in con.execute("SELECT id, name, description, ops FROM objects"):
        con.execute("INSERT INTO search VALUES ('object',?,?,?,?)",
                    (row[0], row[1], f"{row[1] or ''} {row[2] or ''} {row[3] or ''}", "objects"))
    for row in con.execute("SELECT id, name, varps FROM quests"):
        stages = " ".join(s[0] for s in con.execute(
            "SELECT stage FROM quest_stages WHERE quest = ?", (row[0],)).fetchall())
        con.execute("INSERT INTO search VALUES ('quest',?,?,?,?)",
                    (row[0], row[1] or row[0], f"{row[1] or row[0]} {row[0]} {row[2] or ''} {stages}", "quests"))
    for row in con.execute("SELECT id FROM shops"):
        con.execute("INSERT INTO search VALUES ('shop',?,?,?,?)",
                    (row[0], row[0], row[0], "shops"))

    # revision metadata
    header = ""
    readme = content / "README.md"
    if readme.is_file():
        m = re.search(r"<h1>(.*?)</h1>", read_text(readme), re.S)
        if m:
            header = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", m.group(1))).strip()
    try:
        sha = subprocess.run(["git", "-C", str(content), "rev-parse", "HEAD"],
                             capture_output=True, text=True, check=True).stdout.strip()
    except (subprocess.SubprocessError, OSError):
        sha = ""
    con.executemany("INSERT OR REPLACE INTO meta VALUES (?,?)", [
        ("source", "LostCityRS/Content"),
        ("edition", header),
        ("commit", sha),
        ("items", str(items)),
        ("npcs", str(npcs)),
        ("objects", str(objects)),
        ("drops", str(len(drop_rows))),
        ("shops", str(shop_count)),
        ("shop_stock", str(len(stock_rows))),
        ("equip_requirements", str(len(req_rows))),
        ("quests", str(len(quest_rows))),
        ("quest_stages", str(len(stage_rows))),
    ])
    con.commit()
    con.execute("INSERT INTO search(search) VALUES ('optimize')")
    con.commit()
    con.close()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build the 2004scape archive database")
    ap.add_argument("--content", type=Path, required=True, help="path to the Lost City Content checkout")
    ap.add_argument("--out", type=Path, default=Path("2004scape_content.sqlite3"))
    args = ap.parse_args(argv)
    build(args.content.resolve(), args.out.resolve())
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
