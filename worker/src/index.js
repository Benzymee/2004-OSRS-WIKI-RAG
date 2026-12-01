/**
 * Query API for the 2004scape archive.
 *
 * Two layers behind one endpoint:
 *   facts  - items, NPCs, quests, shops extracted from Lost City content (archive.json)
 *   prose  - the 4,558-page 2004-era wiki edition (docs/wiki/<slug>.html)
 *
 * Routes
 *   GET /v1/search?q=TEXT&limit=10&kind=item|npc|quest|shop|object|wiki
 *   GET /v1/page?kind=wiki&slug=SLUG        text/plain
 *   GET /v1/item?name=Rune platebody        JSON facts
 *   GET /v1/npc?name=Lesser demon           JSON facts + drop table
 *   GET /v1/quest?name=mm                   JSON stages
 *   GET /v1/shop?name=swordshop             JSON stock
 *   GET /v1/health
 */

const SITE = "https://benzymee.github.io/2004-OSRS-WIKI-RAG";
const WIKI_INDEX = `${SITE}/data/wiki-index.json`;
const ENTITY_INDEX = `${SITE}/data/search.json`;
const FACTS = `${SITE}/data/archive.json`;
const DOCIDS = `${SITE}/data/docids.json`;
const SHARD = ch => `${SITE}/data/idx/${ch}.json`;
const PAGE = (kind, slug) => (kind === "wiki" ? `${SITE}/wiki/` : `${SITE}/${kind}/`) + slug + ".html";

const TTL = 60 * 60 * 1000;
const MAX_LIMIT = 50;
const MAX_QUERY = 200;
const MAX_PAGE_CHARS = 60000;
const SLUG_RE = /^[A-Za-z0-9_.()+@\-]{1,200}$/;
const KINDS = new Set(["item", "npc", "quest", "shop", "object", "wiki"]);

const cache = { wiki: null, entity: null, facts: null, docids: null, shards: new Map(), at: 0 };

const STOP = new Set(("a about above after again against all also am an and any are as at be because " +
  "been before being below between both but by can could did do does doing down during each few for " +
  "from further had has have having he her here hers herself him himself his how i if in into is it " +
  "its itself just me more most my myself no nor not now of off on once only or other our ours " +
  "ourselves out over own same she should so some such than that the their theirs them themselves " +
  "then there these they this those through to too under until up very was we were what when where " +
  "which while who whom why will with would you your yours yourself yourselves may must might shall " +
  "one two three however get got give find make").split(" "));

function fold(word) {
  if (word.length > 4 && word.endsWith("s") && !word.endsWith("ss")) return word.slice(0, -1);
  return word;
}

function tokenize(text) {
  return text.toLowerCase().split(/[^a-z0-9]+/)
    .filter(t => t.length >= 3 && t.length <= 24 && !STOP.has(t) && !/^[0-9]+$/.test(t))
    .map(fold);
}

async function json(url) {
  const key = new Request(url);
  let res = await caches.default.match(key);
  if (!res) {
    res = await fetch(url, { cf: { cacheTtl: 3600 } });
    if (!res.ok) throw new Error(`${url} -> ${res.status}`);
    res = new Response(res.body, res);
    await caches.default.put(key, res.clone());
  }
  return res.json();
}

async function load(name, url) {
  if (cache[name] && Date.now() - cache.at < TTL) return cache[name];
  const data = await json(url);
  cache[name] = data;
  cache.at = Date.now();
  return data;
}

async function shard(ch) {
  if (cache.shards.has(ch)) return cache.shards.get(ch);
  let data = {};
  try {
    data = await json(SHARD(ch));
  } catch {
    data = {};
  }
  cache.shards.set(ch, data);
  return data;
}

function htmlToText(html) {
  const body = html.split("<article>")[1] || html;
  return body
    .replace(/<script[\s\S]*?<\/script>/gi, " ")
    .replace(/<style[\s\S]*?<\/style>/gi, " ")
    .replace(/<\/?(p|h[1-6]|li|tr|div|br)[^>]*>/gi, "\n")
    .replace(/<[^>]+>/g, "")
    .replace(/&amp;/g, "&").replace(/&lt;/g, "<").replace(/&gt;/g, ">")
    .replace(/&quot;/g, '"').replace(/&#39;/g, "'")
    .replace(/[ \t]+/g, " ")
    .replace(/\n{3,}/g, "\n\n")
    .trim();
}

async function fetchText(url) {
  const key = new Request(url);
  let res = await caches.default.match(key);
  if (!res) {
    res = await fetch(url, { cf: { cacheTtl: 3600 } });
    if (!res.ok) return null;
    res = new Response(res.body, res);
    await caches.default.put(key, res.clone());
  }
  return htmlToText(await res.text());
}

function snippet(text, tokens, width = 220) {
  if (!text) return "";
  const lower = text.toLowerCase();
  let at = -1;
  for (const t of tokens) {
    const i = lower.indexOf(t);
    if (i >= 0 && (at < 0 || i < at)) at = i;
  }
  if (at < 0) return text.slice(0, width).trim() + " …";
  const start = Math.max(0, at - 90);
  return (start > 0 ? "… " : "") + text.slice(start, start + width).replace(/\s+/g, " ").trim() + " …";
}

function jsonOut(payload, status = 200) {
  return new Response(JSON.stringify(payload, null, 2), {
    status,
    headers: {
      "content-type": "application/json; charset=utf-8",
      "access-control-allow-origin": "*",
      "cache-control": "public, max-age=300",
    },
  });
}

const err = (message, status) => jsonOut({ error: message }, status);

function norm(s) {
  return String(s || "").toLowerCase().replace(/[^a-z0-9 ]/g, " ").replace(/\s+/g, " ").trim();
}

function searchTitles(rows, tokens, query, kindFilter) {
  const q = norm(query);
  const out = [];
  for (const row of rows) {
    const [kind, id, name] = row;
    if (kindFilter && kind !== kindFilter) continue;
    const title = norm(name);
    const matched = tokens.filter(t => title.includes(t)).length;
    if (!matched) continue;
    if (tokens.length >= 2 && matched < 2) continue;
    let score = matched * 4;
    if (title === q) score += 100;
    else if (title.startsWith(q)) score += 40;
    score += Math.max(0, 10 - title.length / 10);
    out.push({ kind, id, title: name, score, matched: "title" });
  }
  return out;
}

async function searchBody(tokens, limit) {
  if (!tokens.length) return [];
  const docs = await load("docids", DOCIDS);
  const loaded = await Promise.all(tokens.map(t => shard(t[0])));
  const terms = [];
  tokens.forEach((t, i) => {
    const posting = loaded[i] && loaded[i][t];
    if (posting) terms.push({ t, ids: posting.split(",").map(Number) });
  });
  if (!terms.length) return [];

  const weight = n => 1 / Math.log2(2 + n);
  const tally = new Map();
  for (const term of terms) {
    const w = weight(term.ids.length);
    for (const id of term.ids) {
      const e = tally.get(id);
      if (e) { e.matched += 1; e.score += w; } else tally.set(id, { matched: 1, score: w });
    }
  }
  const full = terms.length;
  let pool = [...tally.entries()].filter(([, e]) => e.matched === full);
  if (!pool.length) pool = [...tally.entries()].filter(([, e]) => e.matched >= Math.max(1, full - 1));
  if (!pool.length) pool = [...tally.entries()];

  return pool
    .map(([id, e]) => ({ kind: "wiki", id: docs[id], title: docs[id].replace(/_/g, " "), score: e.score, matched: "body" }))
    .sort((a, b) => b.score - a.score || a.id.localeCompare(b.id))
    .slice(0, limit);
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (request.method !== "GET") return err("method not allowed", 405);

    if (env && env.WORKER_TOKEN) {
      const token = request.headers.get("x-api-key") || url.searchParams.get("token");
      if (token !== env.WORKER_TOKEN) return err("unauthorized", 401);
    }

    try {
      if (url.pathname === "/v1/health") {
        const facts = await load("facts", FACTS);
        return jsonOut({
          ok: true,
          edition: facts.meta.edition,
          commit: facts.meta.commit,
          counts: { items: facts.items.length, npcs: facts.npcs.length,
                    quests: facts.quests.length, shops: facts.shops.length },
          source: SITE,
        });
      }

      if (url.pathname === "/v1/page") {
        const kind = (url.searchParams.get("kind") || "wiki").toLowerCase();
        const slug = (url.searchParams.get("slug") || "").trim();
        if (!KINDS.has(kind)) return err("unknown kind", 400);
        if (!SLUG_RE.test(slug)) return err("invalid slug", 400);
        const text = await fetchText(PAGE(kind, slug));
        if (text === null) return err("page not found", 404);
        return new Response(text.slice(0, MAX_PAGE_CHARS), {
          headers: {
            "content-type": "text/plain; charset=utf-8",
            "access-control-allow-origin": "*",
            "cache-control": "public, max-age=3600",
          },
        });
      }

      if (["/v1/item", "/v1/npc", "/v1/quest", "/v1/shop"].includes(url.pathname)) {
        const kind = url.pathname.slice(4);
        const name = (url.searchParams.get("name") || "").trim();
        if (!name) return err("missing name", 400);
        const facts = await load("facts", FACTS);
        const rows = facts[kind + "s"] || [];
        const target = norm(name);
        const hit = rows.find(r => norm(r.id) === target) ||
                    rows.find(r => norm(r.name || r.id) === target) ||
                    rows.find(r => norm(r.name || r.id).includes(target));
        if (!hit) return err(`no ${kind} found`, 404);
        return jsonOut(hit);
      }

      if (url.pathname === "/v1/search") {
        const q = (url.searchParams.get("q") || "").trim();
        if (!q) return err("missing q", 400);
        if (q.length > MAX_QUERY) return err("q too long", 400);
        const limit = Math.min(Math.max(parseInt(url.searchParams.get("limit") || "10", 10) || 10, 1), MAX_LIMIT);
        const kindFilter = url.searchParams.get("kind");
        const wantSnippets = url.searchParams.get("snippets") !== "0";
        const started = Date.now();
        const tokens = tokenize(q);

        const entityRows = await load("entity", ENTITY_INDEX);
        const wikiIndex = await load("wiki", WIKI_INDEX);
        // wiki-index rows are [slug, title, title_lower]; normalise to [kind, id, title]
        const wikiRows = wikiIndex.map(([slug, title]) => ["wiki", slug, title]);

        const ranked = [
          ...searchTitles(entityRows, tokens, q, kindFilter),
          ...(kindFilter && kindFilter !== "wiki" ? [] : searchTitles(wikiRows, tokens, q, null)),
        ].sort((a, b) => b.score - a.score);

        // a facts page and a wiki page often share a title; keep the facts one
        const byTitle = new Map();
        for (const hit of ranked) {
          const key = norm(hit.title);
          const existing = byTitle.get(key);
          if (!existing || (existing.kind === "wiki" && hit.kind !== "wiki")) byTitle.set(key, hit);
        }
        const titleHits = [...byTitle.values()].sort((a, b) => b.score - a.score).slice(0, Math.min(limit, 3));

        const seen = new Set(titleHits.map(h => h.kind + ":" + h.id));
        let hits = titleHits;
        if (titleHits.length < limit && !kindFilter) {
          const extra = await searchBody(tokens, limit - titleHits.length);
          hits = titleHits.concat(extra.filter(h => !seen.has(h.kind + ":" + h.id)));
        }
        if (!hits.length && tokens.length) {
          const extra = await searchBody(tokens, limit);
          hits = extra;
        }

        const results = await Promise.all(hits.map(async hit => {
          let text = null;
          if (wantSnippets) {
            try {
              text = await fetchText(PAGE(hit.kind, hit.id));
            } catch {
              text = null;
            }
          }
          return {
            kind: hit.kind,
            title: hit.title,
            id: hit.id,
            url: PAGE(hit.kind, hit.id),
            matched: hit.matched,
            snippet: text ? snippet(text, tokens) : "",
            score: Math.round(hit.score * 100) / 100,
          };
        }));

        return jsonOut({
          query: q,
          took_ms: Date.now() - started,
          count: results.length,
          results,
          attribution: "Server facts from LostCityRS/Content; prose from the Old School RuneScape Wiki, CC BY-NC-SA 3.0",
        });
      }

      return err("unknown route: try /v1/search?q=", 404);
    } catch (e) {
      return err(String((e && e.message) || e), 503);
    }
  },
};
