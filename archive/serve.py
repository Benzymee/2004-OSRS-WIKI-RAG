#!/usr/bin/env python3
"""Read-only JSON HTTP endpoint over the 2004scape archive.

Local only: binds 127.0.0.1. Standard library only.

    python serve.py --port 8765
    curl "http://127.0.0.1:8765/item?name=Rune%20platebody&wiki=1"

Routes
    /                      route list
    /stats                 edition and table counts
    /search?q=TEXT         full-text over items, NPCs, objects, quests, shops
    /item?name=NAME        item facts, wield requirements, dropping NPCs
    /npc?name=NAME         NPC level, options, drop table with chances
    /object?name=NAME      scenery name, size and options
    /shop?name=NAME        shop stock lines
    /quest?name=NAME       quest name, varps and stage constants

Add `&wiki=1` to any entity route to include the matching era wiki page.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import query as archive

ROUTES = {
    "/": ["/stats", "/search?q=", "/item?name=", "/npc?name=", "/object?name=",
          "/shop?name=", "/quest?name="],
}


def respond(handler: BaseHTTPRequestHandler, payload: dict | list, status: int = 200) -> None:
    body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Access-Control-Allow-Origin", "*")
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    handler.wfile.write(body)


class Handler(BaseHTTPRequestHandler):
    server_version = "2004scape-archive/1.0"

    def log_message(self, fmt: str, *args) -> None:  # quieter console
        print(f"{self.address_string()} {fmt % args}")

    def do_GET(self) -> None:
        url = urlparse(self.path)
        params = {k: v[0] for k, v in parse_qs(url.query).items()}
        con = sqlite3.connect(archive.DB)
        con.row_factory = sqlite3.Row
        try:
            if url.path in ROUTES:
                respond(self, {"routes": ROUTES[url.path]})
                return
            if url.path == "/stats":
                respond(self, dict(con.execute("SELECT key, value FROM meta").fetchall()))
                return
            if url.path == "/search":
                text = params.get("q", "").strip()
                if not text:
                    respond(self, {"error": "missing q"}, 400)
                    return
                limit = min(int(params.get("limit", 10)), 50)
                rows = con.execute(
                    "SELECT kind, id, name, snippet(search, 3, '[', ']', ' ... ', 12) AS snippet "
                    "FROM search WHERE search MATCH ? ORDER BY bm25(search) LIMIT ?",
                    (text, limit),
                ).fetchall()
                respond(self, {"query": text, "results": [dict(r) for r in rows]})
                return

            kind = url.path.lstrip("/")
            if kind in archive.BUILDERS:
                name = params.get("name", "").strip()
                if not name:
                    respond(self, {"error": "missing name"}, 400)
                    return
                records = archive.build(con, kind, name, int(params.get("limit", 5)))
                if params.get("wiki") in {"1", "true", "yes"}:
                    records = archive.attach_wiki(records)
                if not records:
                    respond(self, {"error": f"no {kind} found", "query": name}, 404)
                    return
                respond(self, records if len(records) > 1 else records[0])
                return

            respond(self, {"error": "unknown route", "routes": ROUTES["/"]}, 404)
        except (ValueError, sqlite3.Error) as exc:
            respond(self, {"error": str(exc)}, 400)
        finally:
            con.close()


def main() -> None:
    ap = argparse.ArgumentParser(description="Serve the 2004scape archive as JSON")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    args = ap.parse_args()
    if not archive.DB.is_file():
        raise SystemExit("archive database missing (build it with extract_content.py)")
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"2004scape archive on http://{args.host}:{args.port}  (ctrl-c to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
