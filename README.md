# 2004scape archive and wiki RAG

**Live archive: [benzymee.github.io/2004-OSRS-WIKI-RAG](https://benzymee.github.io/2004-OSRS-WIKI-RAG/)** ? or download the repo and open `docs/index.html` offline.

An offline, searchable archive for the 2004-era RuneScape preserved by [Lost City](https://github.com/LostCityRS), built for people playing the 2004scape servers on the 289 content revision.

Two data layers over the same era, one database on top of them:

| Layer | Source | Answers |
|---|---|---|
| **Facts** | Lost City server content, **January 17, 2005** edition | item stats, shop stock, drop rates, wield requirements, quest stages |
| **Prose** | Old School RuneScape wiki, cut off **6 December 2004** | walkthroughs, descriptions, historical context |

Where the two disagree, trust the facts layer: it is extracted from the same content the server runs. The wiki is a filtered *modern* wiki, not contemporaneous 2004 text.

## What you get

| For | Use | What it does |
|---|---|---|
| Cloud agents | `https://2004.benzymeshcwge.site` | one-call API: facts and prose, no local model |
| Players | `docs/` | 7,639 static pages: search, item/NPC/quest/shop pages, clickable drop tables |
| Crawlers and AI | `docs/llms.txt` | a plain-language index of the site and its data |
| AI clients | `archive/mcp_server.py` | seven MCP tools over stdio |
| Scripts and bots | `archive/serve.py` | read-only JSON on `127.0.0.1:8765` |
| Terminal | `archive/query.py` | fast lookups with `--wiki` and `--json` |
| Bulk data | `archive/2004scape_content.sqlite3` | plain SQLite, plus `export_json.py` for JSON dumps |

Everything runs offline. Python 3.10+ and the standard library are the only requirements.

## Query API

**https://2004.benzymeshcwge.site**

```text
GET /v1/item?name=Rune platebody      cost, slot, requirement, quest gate, dropped by
GET /v1/npc?name=Lesser demon         level, options, drop table with real chances
GET /v1/quest?name=mm                 varps, scripts, stage constants
GET /v1/shop?name=swordshop           stock with quantity and price
GET /v1/search?q=?                    titles first, then era wiki text
GET /v1/page?slug=Monkey_Madness_I    article as plain text
```

Facts come from the content database, so `Rune platebody` answers "Defence 40 after Dragon
Slayer" rather than a wiki paraphrase. `worker/openapi.json` is ready to import as a ChatGPT
Action; the source is `worker/` and `npm run deploy` republishes it.

## Quick start: players

Open `docs/index.html` — double-click works, no server needed.

To publish it, in the repository go to **Settings → Pages → Deploy from a branch → `main` → `/docs`**. No build step runs on Pages; the file is committed ready to serve.

Every entity has its own page ? `item/rune_platebody.html`, `npc/lesser_demon.html`, `quest/mm.html` ? rendered as complete HTML rather than client-side, so a browser, a search engine and an AI agent all read the same text. Links in drop tables jump between the NPC and the item, and each page carries its era wiki excerpt.

The search box is progressive enhancement: the index arrives as `assets/search-data.js` (a script, not a `fetch`, so search also works when you open the folder from `file://`), and without JavaScript the site still browses through `browse/item.html`, `browse/npc.html` and the other alphabetical indexes.

For a single portable file there is `docs/standalone.html` ? 1.3 MB with all 7,633 entities, the search and the detail views inlined. Copy it to a USB stick or a phone and it works with no server and no network.

For machines the site also publishes:

| Path | Contents |
|---|---|
| `docs/llms.txt` | what the site is, what each field means, and where the data files are |
| `docs/data/archive.json` | the whole dataset as JSON |
| `docs/data/search.json` | compact `[kind, id, name]` lookup index |
| `docs/sitemap.xml` | every page, for crawlers |
| `docs/standalone.html` | the whole archive as one portable file |
| `docs/robots.txt` | crawl policy and sitemap pointer |

## Quick start: terminal

```powershell
cd archive

python query.py item "Rune platebody"          # cost, slot, wield requirement and quest gate
python query.py npc "Lesser demon"             # level, options, drop table with real chances
python query.py shop dragon                    # stock lines with quantity and price
python query.py quest mm                       # varps and stage constants
python query.py search "rune scimitar"         # full-text across items, NPCs, objects, quests
python query.py item "Rune platebody" --wiki   # add the era wiki excerpt
python query.py npc "Lesser demon" --json      # machine-readable
```

Example, from the January 17, 2005 content:

```
Rune platebody  [rune_platebody]
  cost 65000 gp, free to play, slot torso, weight 22lb
  requires Defence 40 after Dragon Slayer
```

## Quick start: AI clients (MCP)

```json
{
  "mcp": {
    "2004scape-archive": {
      "type": "local",
      "command": ["python", "archive/mcp_server.py"],
      "enabled": true
    }
  }
}
```

Tools: `archive_search`, `archive_item`, `archive_npc`, `archive_object`, `archive_shop`, `archive_quest`, `archive_wiki_page`.

## Quick start: scripts

```powershell
cd archive
python serve.py --port 8765
curl "http://127.0.0.1:8765/item?name=Rune%20platebody&wiki=1"
curl "http://127.0.0.1:8765/npc?name=Lesser%20demon"
curl "http://127.0.0.1:8765/search?q=rune%20scimitar&limit=3"
```

Binds localhost only, read-only. Routes: `/stats`, `/search`, `/item`, `/npc`, `/object`, `/shop`, `/quest`, with `&wiki=1` to attach the era page.

## What is inside

Facts layer, `archive/2004scape_content.sqlite3` (2.5 MB):

| Table | Rows |
|---|---|
| `items` | 2,659 |
| `npcs` | 1,596 |
| `objects` | 3,103 |
| `shops` / `shop_stock` | 206 / 1,696 |
| `drops` | 1,095 |
| `equip_requirements` | 338 |
| `quests` / `quest_stages` | 69 / 1,089 |

Prose layer, `era-wiki/`:

| Item | Size |
|---|---|
| `osrs_wiki_2004_final.db` — 4,558 pages, `pages(title, text)` | 15 MB |
| `OSRSRAG1_era.sqlite3` — 10,409 chunks | 14 MB |
| `quest_rewrites.jsonl` — 68 quest guides rewritten to the era | 140 KB |

The wiki edition keeps pages whose `|release` field is on or before 6 December 2004 and drops the 23,652 later pages — no Hunter, Construction, Slayer, Farming, Grand Exchange or Dragon scimitar — plus 8,576 undated pages.

## Rebuilding

Rebuild the facts layer from any content checkout:

```powershell
git clone https://github.com/LostCityRS/Content content
cd archive
python extract_content.py --content ../content --out 2004scape_content.sqlite3
python build_site.py            # regenerates docs/index.html
```

Point `--content` at a different revision and the database records that edition and commit in its `meta` table, so a rebuild is self-describing. The site, MCP server and JSON endpoint all read the same database.

Wiki retrieval, from `era-wiki/`:

```powershell
python rag_era.py context "dragon scimitar"              # retrieved passages, no model
python rag_era.py show "Monkey Madness I"                # one page or guide, verbatim
python rag_era.py ask "How do I start Monkey Madness?"   # local model answers from passages
```

`context` and `show` never call a model. `ask` uses `RAG_MODEL` when set, otherwise a local Ollama model, and prints the retrieved passages if no model is reachable.

## How the extraction works

- Configs (`.obj`, `.npc`, `.loc`, `.inv`) are `[section]` blocks of `key=value`; repeated sections merge with later keys winning.
- Drop chances use the gap between consecutive thresholds in an `if` / `else if` chain over the `random(N)` denominator, so `1/128` means what it says rather than a raw threshold.
- Wield requirements parse composite procedure names: `@levelrequire_dragon_slayer_quest_defence(40, …)` becomes "Defence 40 after Dragon Slayer".
- Quest names come from the quest list interface, keyed by the same ids the quest folders use.

`archive/README.md` documents each rule and its edge cases.

## Limitations

- Config merge order follows sorted paths, which approximates the official build order; where two files set the same key, the later path wins.
- NPC combat stats live in engine parameters rather than configs, so they are not in `items`/`npcs`.
- Drop tables branching on variables other than `random(N)` are captured only where a random chain exists.
- The wiki prose is a cleaned *modern* wiki, not a verbatim 2004 snapshot: the earliest available OSRS wiki revisions date from 2013.
- The site is a single client-rendered file, so individual pages are not independently indexable by search engines.

## Attribution and licence

Content facts are derived from [LostCityRS/Content](https://github.com/LostCityRS/Content). Its source code is MIT; the game assets and data inside are the intellectual property of Jagex Ltd and are included there for historical preservation. This repository republishes derived facts only — no models, sprites, caches or other assets — with attribution to Lost City and Jagex. Use it non-commercially.

Wiki text originates from the [Old School RuneScape Wiki](https://oldschool.runescape.wiki) under CC BY-NC-SA 3.0: attribution required, non-commercial use only, share-alike. The rewritten quest guides carry the same licence.

## Repository layout

```
archive/     facts layer: extractor, database, CLI, JSON server, MCP server, site builder
docs/        generated offline site (GitHub Pages ready)
era-wiki/    prose layer: 2004-era wiki edition, index and retrieval tool
```
