# 2004 OSRS Wiki RAG

Two layers over the same era: a **content-grounded archive** built from the Lost City server content, and a **wiki RAG** over a 2004-era edition of the Old School RuneScape wiki cut off at **6 December 2004** — the release of Monkey Madness I, and before the Dragon scimitar (29 March 2005).

Retrieval and reading run offline. Nothing is uploaded anywhere.

| Layer | Location | Answers |
|---|---|---|
| Facts | `archive/` | item stats, shops, drop rates, wield requirements, quest stages — straight from the server content |
| Prose | `era-wiki/` | era wiki text and rewritten quest guides, for context and walkthroughs |

Start with the archive when you need a number, the wiki when you need an explanation. Where they disagree, the archive reflects the server revision.

## Contents

| File | Size | Purpose |
|---|---|---|
| `archive/2004scape_content.sqlite3` | 2.5 MB | content-grounded facts for the January 17, 2005 edition |
| `archive/extract_content.py` | 15 KB | builds that database from a Lost City content checkout |
| `archive/query.py` | 11 KB | CLI lookups, full-text search, `--wiki`, `--json` |
| `archive/wikilink.py` | 3 KB | joins archive records to era wiki pages |
| `archive/serve.py` | 4 KB | read-only JSON HTTP endpoint on 127.0.0.1 |
| `archive/export_json.py` | 2 KB | dumps the tables to plain JSON |
| `archive/build_site.py` | 13 KB | builds the offline site |
| `archive/mcp_server.py` | 8 KB | MCP tools for AI clients |
| `docs/index.html` | 2.1 MB | searchable offline site, data embedded, Pages-ready |
| `era-wiki/rag_era.py` | 14 KB | retrieval and reading tool |
| `era-wiki/OSRSRAG1_era.sqlite3` | 14 MB | prebuilt index, 10,409 chunks |
| `era-wiki/osrs_wiki_2004_final.db` | 15 MB | era wiki edition, 4,558 pages (`pages(title, text)`) |
| `era-wiki/quest_rewrites.jsonl` | 140 KB | 68 quest guides rewritten to the 2004 era |
| `era-wiki/manifest.json` | 2 KB | build statistics and cutoff rule |
| `era-wiki/final_build_report.json` | 96 B | final edition counts |
| `era-wiki/build_final.py`, `era-wiki/fix_rewrites.py` | 4 KB | edition build and repair helpers |

## Requirements

- Python 3.10+
- Both tools need only the standard library (`sqlite3`)
- Optional: a local Ollama instance, or the `opencode` CLI, for the wiki `ask` command

## Usage

Archive lookups, from `archive/`:

```powershell
python query.py item "Rune platebody"     # cost, worn slot, requirement, quest gate
python query.py npc "Lesser demon"        # level, options, drop table with rates
python query.py shop dragon               # stock lines with quantity and price
python query.py quest dragon              # varps and stage constants
python query.py search "rune scimitar"    # full-text across items, NPCs, objects
python query.py item "Rune platebody" --wiki   # add the era wiki prose
python serve.py --port 8765               # JSON endpoint for other tools
python build_site.py                       # rebuild docs/index.html
```

For people, open `docs/index.html` ? search box, item/NPC/quest pages, clickable drop
tables. For automation, `serve.py` or `mcp_server.py`.

Wiki retrieval, from `era-wiki/`:

```powershell
python rag_era.py context "dragon scimitar"        # retrieved passages, no generation
python rag_era.py show "Monkey Madness I"          # one page or quest guide, verbatim
python rag_era.py ask "How do I start Monkey Madness?"   # local model answers from the passages
python rag_era.py index                            # rebuild the index from local files
```

`context` and `show` never call a model. `ask` uses `RAG_MODEL` when set, otherwise a local Ollama model, and falls back to printing the retrieved passages if no model is reachable.

## What is in the edition

- 4,558 pages whose `|release` field is on or before 6 December 2004
- 23,652 later pages excluded entirely — Hunter, Construction, Slayer, Farming, the Grand Exchange, the Dragon scimitar and Monkey Madness II among them
- 8,576 undated pages excluded
- Included pages are era-cleaned: lines naming post-2004 content are removed, along with History, Trivia, Update history, Gallery, See also and References sections

## Index layout

The index is an SQLite database with two tables:

- `chunks(id, path, part, body)` — 10,409 text chunks taken from the era wiki database, era-cleaned page text, the quest rewrites and the edition's build notes
- `state(path, mtime, size)` — build bookkeeping used by `index` for incremental updates

Retrieval is keyword based: candidate chunks are filtered on the longest query term and ranked by term coverage and length-normalised frequency. Source labels in results are the file paths that were indexed at build time; some of those files are build-time notes that are not shipped here.

## Limitations

This is a **filtered and cleaned edition of current wiki pages**, not a historical archive. The source dump holds only present-day revisions — the earliest available OSRS wiki revisions date from 2013 — so contemporaneous 2004 page text does not exist. Clean-up removes references to later content, but the underlying descriptions still reflect the modern OSRS game rather than a verbatim 2004 RuneScape snapshot. Quest steps and item or location facts are kept where they were available by the cutoff.

## Attribution and licence

Wiki text originates from the [Old School RuneScape Wiki](https://oldschool.runescape.wiki) and is licensed under CC BY-NC-SA 3.0: attribution required, non-commercial use only, share-alike. The rewritten quest guides are derived from that text and carry the same licence.
