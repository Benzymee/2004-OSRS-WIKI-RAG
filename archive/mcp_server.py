#!/usr/bin/env python3
"""Model Context Protocol server for the 2004scape archive.

Speaks JSON-RPC over stdio and exposes the archive as tools, so an AI client can
look up items, NPCs, drops, shops and quests directly instead of being handed JSON.

Standard library only. Register it in a client config, for example:

    {
      "mcp": {
        "2004scape-archive": {
          "type": "local",
          "command": ["python", "archive/mcp_server.py"],
          "enabled": true
        }
      }
    }
"""
from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import query as archive  # noqa: E402
import wikilink  # noqa: E402

SERVER = {"name": "2004scape-archive", "version": "1.0.0"}
PROTOCOLS = {"2025-06-18", "2025-03-26", "2024-11-05"}
DEFAULT_PROTOCOL = "2025-06-18"

TOOLS = [
    {
        "name": "archive_search",
        "description": "Full-text search across 2004scape items, NPCs, objects, quests and shops.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "search text, e.g. 'rune scimitar'"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 50, "default": 10},
            },
            "required": ["query"],
        },
    },
    {
        "name": "archive_item",
        "description": "Item facts: examine text, cost, members, worn slot, weight, wield requirements (including quest gates) and which NPCs drop it.",
        "inputSchema": {
            "type": "object",
            "properties": {"name": {"type": "string", "description": "item name or id, e.g. 'Rune platebody'"}},
            "required": ["name"],
        },
    },
    {
        "name": "archive_npc",
        "description": "NPC facts: combat level, options and full drop table with per-branch chances.",
        "inputSchema": {
            "type": "object",
            "properties": {"name": {"type": "string", "description": "NPC name or id, e.g. 'Lesser demon'"}},
            "required": ["name"],
        },
    },
    {
        "name": "archive_object",
        "description": "Scenery/object facts: name, examine text, size and options.",
        "inputSchema": {
            "type": "object",
            "properties": {"name": {"type": "string", "description": "object name or id, e.g. 'Furnace'"}},
            "required": ["name"],
        },
    },
    {
        "name": "archive_shop",
        "description": "Shop stock lines with quantity and price.",
        "inputSchema": {
            "type": "object",
            "properties": {"name": {"type": "string", "description": "shop id or fragment, e.g. 'dragon'"}},
            "required": ["name"],
        },
    },
    {
        "name": "archive_quest",
        "description": "Quest by id or name: varps, script count and the stage constants that track progress.",
        "inputSchema": {
            "type": "object",
            "properties": {"name": {"type": "string", "description": "quest id or name, e.g. 'mm' or 'Monkey Madness'"}},
            "required": ["name"],
        },
    },
    {
        "name": "archive_wiki_page",
        "description": "2004-era wiki page text (cutoff 6 December 2004) for context and walkthroughs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "page or entity name, e.g. 'Dragon Slayer I'"},
                "chars": {"type": "integer", "minimum": 200, "maximum": 6000, "default": 1200},
            },
            "required": ["title"],
        },
    },
]


def text_result(text: str) -> dict:
    return {"content": [{"type": "text", "text": text}], "isError": False}


def error_result(message: str) -> dict:
    return {"content": [{"type": "text", "text": message}], "isError": True}


def tool_search(con, args: dict) -> dict:
    query = (args.get("query") or "").strip()
    if not query:
        return error_result("query is required")
    limit = int(args.get("limit") or 10)
    rows = con.execute(
        "SELECT kind, id, name FROM search WHERE search MATCH ? ORDER BY bm25(search) LIMIT ?",
        (query, max(1, min(limit, 50))),
    ).fetchall()
    if not rows:
        return text_result(f"No matches for {query!r}.")
    lines = [f"{r['kind']:<7} {r['name'] or r['id']}  ({r['id']})" for r in rows]
    return text_result("\n".join(lines))


def tool_entity(con, kind: str, args: dict) -> dict:
    name = (args.get("name") or "").strip()
    if not name:
        return error_result("name is required")
    records = archive.build(con, kind, name, 3)
    if not records:
        return text_result(f"No {kind} matched {name!r}.")
    records = archive.attach_wiki(records)
    return text_result("\n\n".join(archive.to_text(r).rstrip() for r in records))


def tool_wiki(_con, args: dict) -> dict:
    title = (args.get("title") or "").strip()
    if not title:
        return error_result("title is required")
    if not wikilink.available():
        return error_result("era wiki edition is not present next to the archive")
    page = wikilink.page(title)
    if not page:
        return text_result(f"No era wiki page matched {title!r}.")
    chars = max(200, min(int(args.get("chars") or 1200), 6000))
    body = wikilink.excerpt(page["title"], chars)
    return text_result(f"# {page['title']}\n\n{body}")


def dispatch(con, name: str, args: dict) -> dict:
    if name == "archive_search":
        return tool_search(con, args)
    if name in {"archive_item", "archive_npc", "archive_object", "archive_shop", "archive_quest"}:
        return tool_entity(con, name.split("_", 1)[1], args)
    if name == "archive_wiki_page":
        return tool_wiki(con, args)
    return error_result(f"unknown tool: {name}")


def handle(con, message: dict) -> dict | None:
    method = message.get("method")
    rid = message.get("id")
    params = message.get("params") or {}

    if method == "initialize":
        requested = params.get("protocolVersion")
        version = requested if requested in PROTOCOLS else DEFAULT_PROTOCOL
        return {
            "jsonrpc": "2.0", "id": rid,
            "result": {
                "protocolVersion": version,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": SERVER,
            },
        }
    if method in {"notifications/initialized", "notifications/cancelled"}:
        return None
    if method == "ping":
        return {"jsonrpc": "2.0", "id": rid, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": rid, "result": {"tools": TOOLS}}
    if method == "tools/call":
        name = params.get("name", "")
        args = params.get("arguments") or {}
        try:
            result = dispatch(con, name, args)
        except Exception as exc:  # keep the server alive on bad input
            traceback.print_exc(file=sys.stderr)
            result = error_result(f"{type(exc).__name__}: {exc}")
        return {"jsonrpc": "2.0", "id": rid, "result": result}
    if rid is None:
        return None
    return {"jsonrpc": "2.0", "id": rid,
            "error": {"code": -32601, "message": f"method not found: {method}"}}


def main() -> int:
    if not archive.DB.is_file():
        print("archive database missing; build it with extract_content.py", file=sys.stderr)
        return 1
    con = archive.connect()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            print("skipping malformed line", file=sys.stderr)
            continue
        response = handle(con, message)
        if response is not None:
            sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
