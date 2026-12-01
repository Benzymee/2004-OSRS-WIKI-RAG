# 2004scape archive API

Query endpoint over both layers of the 2004 edition:

- **facts** — items, NPCs, quests, shops extracted from Lost City content (`docs/data/archive.json`)
- **prose** — the 4,558-page 2004-era wiki edition (`docs/wiki/<slug>.html`)

Live: **https://2004.benzymeshcwge.site**

## Routes

```text
GET /v1/search?q=rune platebody&limit=5     titles, then article text; snippets and links
GET /v1/item?name=Rune platebody            cost, slot, wield requirement, quest gate, dropped by
GET /v1/npc?name=Lesser demon               level, options, drop table with real chances
GET /v1/quest?name=mm                       varps, script count, stage constants
GET /v1/shop?name=swordshop                 stock lines with quantity and price
GET /v1/page?slug=Monkey_Madness_I&kind=wiki  article as plain text
GET /v1/health                              edition, content commit, counts
```

`/v1/search` options: `limit` (1–50), `kind=item|npc|quest|shop|object|wiki`, `snippets=0`.

Facts are answered from the archive database, so numbers match the server revision rather than
a wiki: `Rune platebody` reports "Defence 40 after Dragon Slayer", and the drop table for
`Lesser demon` sums to 128.

## Deploy

```powershell
cd worker
npm install
npx wrangler login      # once per machine
npm run deploy
```

`wrangler.toml` pins the custom domain `2004.benzymeshcwge.site`; the `workers.dev` hostname
stays disabled so the Cloudflare account subdomain never appears publicly.

## Test

```powershell
node test-local.mjs     # runs the handler in Node against the live Pages data
curl "https://2004.benzymeshcwge.site/v1/item?name=Rune%20platebody"
```

## Wiring a cloud agent

Import `openapi.json` into a ChatGPT custom GPT, or point an MCP/HTTP bridge at it. For
natural questions, give the agent `/v1/search` first and `/v1/page` for the article body.
