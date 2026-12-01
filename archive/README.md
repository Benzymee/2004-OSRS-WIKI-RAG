# 2004scape archive (content-grounded)

A database built from the Lost City content repository, so the facts match the server revision instead of a modern wiki. It sits alongside the era wiki index in `../era-wiki/`: the database is the factual layer, the wiki index is the prose layer.

Edition built here: **Lost City - January 17, 2005** (content commit `a6080908`).

## What it contains

| Table | Rows | Meaning |
|---|---|---|
| `items` | 2,659 | item configs: name, examine, cost, members, stackable, tradeable, worn slot, weight, options |
| `npcs` | 1,596 | NPC configs: name, examine, shown combat level, options |
| `objects` | 3,103 | object configs: name, examine, size, options |
| `shops` / `shop_stock` | 206 / 1,696 | shop inventories with quantity and price per item |
| `drops` | 1,095 | drop branches with the actual probability, e.g. `1/128` |
| `equip_requirements` | 338 | wield requirements, including quest gates |
| `quests` / `quest_stages` | 69 / 1,089 | quest ids, varps, and stage constants |
| `search` | FTS5 | full-text over items, NPCs and objects |

## Usage

```powershell
python query.py stats
python query.py item "Rune platebody"      # cost, slot, wield requirement and quest gate
python query.py npc "Lesser demon"         # level, options, full drop table with rates
python query.py drops "Fire giant"
python query.py object "Furnace"
python query.py shop dragon                # stock lines with quantity and price
python query.py quest dragon               # varps and stage constants
python query.py search "rune scimitar"     # full-text across items, NPCs, objects
```

## Wiki linking

`--wiki` joins an archive record to its page in the era wiki edition next door, so one
lookup returns the server fact and the prose:

```powershell
python query.py item "Rune platebody" --wiki
python query.py quest mm --wiki
```

Matching is conservative: exact title first, then a prefix match that prefers titles
without a parenthetical suffix. When nothing fits, no wiki block is printed rather than
guessing.

## JSON endpoint

```powershell
python serve.py --port 8765
curl "http://127.0.0.1:8765/item?name=Rune%20platebody&wiki=1"
curl "http://127.0.0.1:8765/npc?name=Lesser%20demon"
curl "http://127.0.0.1:8765/search?q=rune%20scimitar&limit=3"
```

Binds `127.0.0.1` only, read-only, standard library only. Routes: `/stats`, `/search`,
`/item`, `/npc`, `/object`, `/shop`, `/quest`; add `&wiki=1` to include the era wiki page.
Errors come back as `{"error": ...}` with a 400 or 404.

## Offline site

```powershell
python build_site.py
```

Writes `../docs/`: one complete HTML page per item, NPC, quest, shop and object (7,639 in
total), plus an index with search, alphabetical browse pages, and machine files.

- Pages are rendered as HTML on the server side of the build, so crawlers and AI agents read
  the same content a browser shows. No client-side rendering.
- `assets/search-data.js` powers the search box (a script tag, so it also works from
  `file://`), `data/search.json` carries the same index for programs, `data/archive.json` is the whole dataset;
  `llms.txt` explains both to an agent; `sitemap.xml` and `robots.txt` cover crawling.
- `standalone.html` inlines everything (1.3 MB) for offline single-file use.
- GitHub Pages serves it from `main` -> `/docs` with no build step.

`--base-url` sets the absolute URL used in the sitemap, `llms.txt` and `robots.txt`.

## MCP server

```powershell
python mcp_server.py        # JSON-RPC over stdio
```

Tools: `archive_search`, `archive_item`, `archive_npc`, `archive_object`, `archive_shop`,
`archive_quest`, `archive_wiki_page`. Example client entry:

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

## JSON export

```powershell
python export_json.py --out json
```

One file per table plus `index.json`, for tools that cannot read SQLite. The output folder
is git-ignored: regenerate it rather than committing a second copy of the data.

## Rebuilding

```powershell
python extract_content.py --content /path/to/LostCityRS-Content --out 2004scape_content.sqlite3
```

Point `--content` at any checkout of [LostCityRS/Content](https://github.com/LostCityRS/Content); the database records the edition line from its README and the commit it was built from. Only the standard library is needed.

## How the extraction works

- **Configs** (`.obj`, `.npc`, `.loc`, `.inv`) are `[section]` blocks of `key=value` lines. Repeated sections merge, later keys win, which mirrors partial redefinitions spread across files.
- **Drops** come from `drop tables/*.rs2`. A branch's chance is the gap between its threshold and the previous threshold in the same `if` / `else if` chain, over the `random(N)` denominator. `obj_add` calls that resolve through a procedure (`~randomjewel`) or through `npc_param(death_drop)` are recorded as such rather than guessed.
- **Wield requirements** come from `levelrequire/scripts/*.rs2`, where entries such as `@levelrequire_dragon_slayer_quest_defence(40, ...)` yield "Defence 40 after Dragon Slayer".
- **Quests** are the `quests/quest_*` folders: varps from the configs, stages from the `^quest_<id>_<stage> = N` constants, and display names from the quest list interface (`scripts/player/interfaces/questlist.if`), which keys each name by the same quest id — 67 of 69 quests resolve a name.

## Known limits

- Config merge order follows sorted file paths, which approximates but does not reproduce the official build order. If two files redefine the same key, the later path wins.
- Unnamed scenery blocks are skipped, so `objects` is smaller than the raw block count.
- NPC combat stats (attack, defence, hitpoints) live in engine code and parameters rather than the configs, so they are not in this table.
- Drop tables that branch on variables other than `random(N)` are captured only where a `$random < N` chain exists.

## Licensing

Content facts are derived from the Lost City content repository. Its source code is MIT; the assets and game data inside are the intellectual property of Jagex Ltd and are included there for historical preservation. This archive republishes derived facts only — no models, sprites, caches or other assets — with attribution to Lost City and Jagex. Use it non-commercially.
