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
