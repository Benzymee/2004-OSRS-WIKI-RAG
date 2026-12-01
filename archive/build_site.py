#!/usr/bin/env python3
"""Generate the archive site: static pages for humans, plain data for machines.

    python build_site.py                     # writes ../docs
    python build_site.py --base-url https://example.org/thing

Output layout:

    docs/index.html            search landing page
    docs/item/<id>.html        one page per item
    docs/npc/<id>.html         one page per NPC
    docs/quest/<id>.html       one page per quest
    docs/shop/<id>.html        one page per shop
    docs/object/<id>.html      one page per scenery object
    docs/data/search.json      compact search index
    docs/data/archive.json     the whole dataset as JSON
    docs/llms.txt              index for AI agents and crawlers
    docs/robots.txt            crawl policy and sitemap pointer
    docs/sitemap.xml           every page

Every page is complete HTML with no client-side rendering, so a browser, a
crawler and an AI agent all read the same content. The search box is progressive
enhancement: without JavaScript the site still browses through its index pages.
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
from pathlib import Path

HERE = Path(__file__).resolve().parent
DB = HERE / "2004scape_content.sqlite3"
EXCERPT = 320

STYLE = """\
:root{--bg:#15171a;--panel:#1d2024;--line:#2b3036;--text:#e6e6e6;--dim:#9aa3ad;
--accent:#c8a24a;--max:760px}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);
font:15px/1.55 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
a{color:var(--accent);text-decoration:none}
a:hover{text-decoration:underline}
header.site{border-bottom:1px solid var(--line);padding:14px 20px}
header.site a.brand{font-weight:600;color:var(--text);letter-spacing:.2px}
header.site .sub{color:var(--dim);font-size:12.5px;margin-top:2px}
main{max-width:var(--max);margin:0 auto;padding:22px 20px 60px}
h1{margin:0 0 4px;font-size:24px;line-height:1.25}
h2{font-size:13px;text-transform:uppercase;letter-spacing:.7px;color:var(--dim);margin:26px 0 8px}
.muted{color:var(--dim)}
.facts{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0 6px;padding:0;list-style:none}
.facts li{border:1px solid var(--line);border-radius:6px;padding:3px 9px;font-size:12.5px;color:var(--dim)}
.facts b{color:var(--text);font-weight:600}
table{border-collapse:collapse;width:100%;font-size:13.5px}
th,td{padding:6px 8px;border-bottom:1px solid var(--line);text-align:left}
th{color:var(--dim);font-weight:500;font-size:11.5px;text-transform:uppercase;letter-spacing:.5px}
td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}
td.n{color:var(--accent)}
.excerpt{border-left:2px solid var(--line);padding-left:12px;color:#cfd5db;margin:8px 0}
.crumbs{font-size:12.5px;color:var(--dim);margin-bottom:14px}
.crumbs a{color:var(--dim)}
footer{border-top:1px solid var(--line);margin-top:40px;padding-top:12px;color:var(--dim);font-size:12px}
#q{width:100%;padding:10px 12px;border-radius:8px;border:1px solid var(--line);
background:#101214;color:var(--text);font-size:15px}
#q:focus{outline:1px solid var(--accent);border-color:var(--accent)}
#hits{margin-top:14px}
.hit{display:flex;justify-content:space-between;gap:10px;padding:7px 9px;border-radius:6px}
.hit:hover{background:var(--panel)}
.hit .k{color:var(--dim);font-size:11px;text-transform:uppercase;letter-spacing:.5px;padding-top:2px}
.cols{columns:2;column-gap:26px;font-size:14px}
@media(max-width:620px){.cols{columns:1}}
"""

SEARCH_JS = """\
(function () {
  const q = document.getElementById('q');
  if (!q) return;
  const hits = document.getElementById('hits');
  const base = document.body.dataset.base || '.';
  const INDEX = window.ARCHIVE_SEARCH || [];

  function esc(t) {
    return String(t).replace(/[&<>]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
  }

  function render(rows) {
    hits.innerHTML = '';
    if (!rows.length) { hits.innerHTML = '<p class="muted">No matches.</p>'; return; }
    const frag = document.createDocumentFragment();
    rows.slice(0, 80).forEach(r => {
      const a = document.createElement('a');
      a.className = 'hit';
      a.href = base + '/' + r[0] + '/' + r[1] + '.html';
      a.innerHTML = '<span>' + esc(r[2]) + '</span><span class="k">' + r[0] + '</span>';
      frag.appendChild(a);
    });
    hits.appendChild(frag);
  }

  q.addEventListener('input', () => {
    const text = q.value.trim().toLowerCase();
    if (!text) { hits.innerHTML = ''; return; }
    render(INDEX.filter(r => r[2].toLowerCase().includes(text) || r[1].includes(text)));
  });
})();
"""



STANDALONE_JS = """\
(function () {
  const D = window.ARCHIVE_DATA;
  const KINDS = [['item','items'],['npc','npcs'],['quest','quests'],['shop','shops'],['object','objects']];
  const ALL = [];
  KINDS.forEach(([k, key]) => (D[key] || []).forEach(r => ALL.push({ k: k, r: r })));
  const q = document.getElementById('q');
  const hits = document.getElementById('hits');
  const view = document.getElementById('view');

  function esc(t) {
    return String(t === null || t === undefined ? '' : t)
      .replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  }
  function pretty(id) {
    return String(id).replace(/^~/, '').replace(/_/g, ' ').replace(/([a-z])([A-Z])/g, '$1 $2')
      .replace(/\b\w/g, c => c.toUpperCase());
  }
  function find(kind, name) {
    return ALL.find(x => x.k === kind && (x.r.name || x.r.id) === name) || null;
  }
  function go(kind, name) {
    const hit = find(kind, name);
    if (hit) { q.value = ''; hits.innerHTML = ''; show(hit.k, hit.r); }
  }
  function facts(list) {
    const kept = list.filter(Boolean);
    return kept.length ? '<ul class="facts">' + kept.map(f => '<li>' + f + '</li>').join('') + '</ul>' : '';
  }
  function rows(headers, data, numeric) {
    const num = numeric || [];
    let h = '<table><thead><tr>' + headers.map((x, i) =>
      '<th' + (num.includes(i) ? ' class="n"' : '') + '>' + esc(x) + '</th>').join('') + '</tr></thead><tbody>';
    data.forEach(r => {
      h += '<tr>' + r.map((c, i) => '<td' + (num.includes(i) ? ' class="n"' : '') + '>' + c + '</td>').join('') + '</tr>';
    });
    return h + '</tbody></table>';
  }
  function show(kind, r) {
    let h = '';
    if (kind === 'item') {
      h = '<h1>' + esc(r.name) + '</h1><p class="muted">' + esc(r.desc || '') + '</p>' +
        facts([r.cost ? '<b>' + r.cost.toLocaleString() + '</b> gp' : '',
               r.members ? 'members' : 'free to play',
               r.slot ? 'slot <b>' + esc(r.slot) + '</b>' : '',
               r.weight ? 'weight <b>' + esc(r.weight) + '</b>' : '',
               r.stackable ? 'stackable' : '',
               r.tradeable === false ? 'untradeable' : '']);
      if (r.reqs && r.reqs.length) {
        h += '<h2>Required to wield</h2>' + rows(['Skill', 'Level', 'Quest'],
          r.reqs.map(x => [esc(x.skill), String(x.level), x.gate ? esc(pretty(x.gate)) : '?']), [1]);
      }
      if (r.drops_from && r.drops_from.length) {
        h += '<h2>Dropped by</h2><p>' + r.drops_from.map(n =>
          '<a data-go="' + esc(n) + '" data-kind="npc">' + esc(pretty(n)) + '</a>').join(', ') + '</p>';
      }
    } else if (kind === 'npc') {
      h = '<h1>' + esc(r.name || r.id) + '</h1><p class="muted">' + esc(r.desc || '') + '</p>' +
        facts([r.level ? 'combat level <b>' + esc(r.level) + '</b>' : 'no level shown',
               r.ops ? esc(r.ops) : '']);
      if (r.drops && r.drops.length) {
        h += '<h2>Drops</h2>' + rows(['Item', 'Qty', 'Chance'], r.drops.map(d => [
          find('item', pretty(d.item)) ? '<a data-go="' + esc(d.item) + '" data-kind="item">' + esc(pretty(d.item)) + '</a>' : esc(pretty(d.item)),
          esc(d.qty), esc(d.rate)]), [1, 2]);
      }
    } else if (kind === 'quest') {
      h = '<h1>' + esc(r.name || r.id) + '</h1><p class="muted">' + esc(r.id) + ' ? ' + r.scripts + ' scripts</p>';
      if (r.stages && r.stages.length) {
        h += '<h2>Stages</h2>' + rows(['Value', 'Stage', 'Constant'],
          r.stages.map(s => [String(s.v), esc(pretty(s.stage)), '<span class="muted">' + esc(s.name) + '</span>']), [0]);
      }
    } else if (kind === 'shop') {
      h = '<h1>' + esc(r.id) + '</h1><p class="muted">shop ? ' + r.stock.length + ' lines</p>' +
        '<h2>Stock</h2>' + rows(['Item', 'Qty', 'Price'], r.stock.map(s => [esc(pretty(s.item)), esc(s.qty), esc(s.price)]), [1, 2]);
    } else {
      h = '<h1>' + esc(r.name) + '</h1><p class="muted">' + esc(r.desc || '') + '</p>' +
        facts([r.size ? 'size <b>' + esc(r.size) + '</b>' : '', r.ops ? esc(r.ops) : '']);
    }
    view.innerHTML = h;
  }
  view.addEventListener('click', e => {
    const a = e.target.closest('[data-go]');
    if (a) go(a.dataset.kind, a.dataset.go);
  });
  q.addEventListener('input', () => {
    const text = q.value.trim().toLowerCase();
    hits.innerHTML = '';
    if (!text) return;
    const found = ALL.filter(x => (x.r.name || x.r.id || '').toLowerCase().includes(text) || (x.r.id || '').includes(text));
    if (!found.length) { hits.innerHTML = '<p class="muted">No matches.</p>'; return; }
    found.slice(0, 120).forEach(x => {
      const b = document.createElement('a');
      b.className = 'hit';
      b.innerHTML = '<span>' + esc(x.r.name || x.r.id) + '</span><span class="k">' + x.k + '</span>';
      b.onclick = () => { hits.innerHTML = ''; q.value = ''; show(x.k, x.r); };
      hits.appendChild(b);
    });
  });
})();
"""


def esc(text) -> str:
    return (str(text if text is not None else "")
            .replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


def title(text: str) -> str:
    return " ".join(w.capitalize() for w in str(text).replace("_", " ").split())


_WIKI: dict[str, dict | None] = {}


def wiki_cached(key: str, name: str) -> dict | None:
    if key not in _WIKI:
        _WIKI[key] = wiki_excerpt(name)
    return _WIKI[key]


def wiki_excerpt(name: str) -> dict | None:
    try:
        import wikilink
    except ImportError:
        return None
    if not wikilink.available() or not name:
        return None
    page = wikilink.resolve(name)
    if not page:
        return None
    return {"title": page, "text": wikilink.excerpt(page, EXCERPT)}


def page(title_text: str, body: str, *, base: str, root: str, description: str = "",
         jsonld: dict | None = None) -> str:
    ld = ""
    if jsonld:
        ld = ('<script type="application/ld+json">'
              + json.dumps(jsonld, ensure_ascii=False).replace("</", "<\\/") + "</script>")
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title_text)}</title>
<meta name="description" content="{esc(description)}">
<link rel="stylesheet" href="{root}/assets/style.css">
{ld}
</head>
<body data-base="{root}">
<header class="site">
  <a class="brand" href="{root}/index.html">2004scape archive</a>
  <div class="sub">Lost City content, January 17, 2005 edition</div>
</header>
<main>
{body}
<footer>
  Derived from <a href="https://github.com/LostCityRS/Content">LostCityRS/Content</a> and the
  <a href="https://oldschool.runescape.wiki">2004-era OSRS wiki</a>.
  <a href="{root}/llms.txt">llms.txt</a> · <a href="{root}/data/archive.json">full data</a>
</footer>
</main>
</body>
</html>
"""


def facts(items: list[str]) -> str:
    kept = [f for f in items if f]
    if not kept:
        return ""
    return "<ul class=\"facts\">" + "".join(f"<li>{f}</li>" for f in kept) + "</ul>"


def table(headers: list[str], rows: list[list[str]], numeric: set[int] | None = None) -> str:
    numeric = numeric or set()

    def cls(i: int) -> str:
        return ' class="n"' if i in numeric else ""

    head = "".join(f'<th{cls(i)} scope="col">{esc(h)}</th>' for i, h in enumerate(headers))
    body = "".join(
        "<tr>" + "".join(f"<td{cls(i)}>{c}</td>" for i, c in enumerate(row)) + "</tr>"
        for row in rows)
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


VALID: dict[str, set[str]] = {}


def prettify(ident: str) -> str:
    text = str(ident).lstrip("~").replace("_", " ").strip()
    text = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text)
    return text.title()


def link(kind: str, ident: str, label: str, root: str) -> str:
    if ident not in VALID.get(kind, ()):
        return f'<span class="muted">{esc(label)}</span>'
    return f'<a href="{root}/{kind}/{ident}.html">{esc(label)}</a>'


def wiki_block(wiki: dict | None) -> str:
    if not wiki:
        return ""
    return (f"<h2>From the era wiki</h2>"
            f"<p class=\"excerpt\">{esc(wiki['text'])}</p>")


# ---------------------------------------------------------------------------
# data
# ---------------------------------------------------------------------------

def load(con: sqlite3.Connection) -> dict:
    meta = dict(con.execute("SELECT key, value FROM meta").fetchall())

    reqs: dict[str, list] = {}
    for r in con.execute("SELECT item, skill, level, quest_gate FROM equip_requirements"):
        reqs.setdefault(r[0], []).append({"skill": r[1], "level": r[2], "gate": r[3]})

    drops: dict[str, list] = {}
    for r in con.execute("SELECT npc, item, quantity, piece, denominator FROM drops ORDER BY threshold"):
        drops.setdefault(r[0], []).append(
            {"item": r[1], "qty": r[2],
             "rate": f"{r[3]}/{r[4]}" if r[3] and r[4] else "always"})

    dropped_by: dict[str, list] = {}
    for npc, rows in drops.items():
        for d in rows:
            dropped_by.setdefault(d["item"], []).append(npc)

    items = [{
        "id": r[0], "name": r[1], "desc": r[2], "cost": r[3], "members": r[4],
        "stackable": r[5], "tradeable": r[6], "slot": r[7], "weight": r[8], "ops": r[9],
        "reqs": reqs.get(r[0], []),
        "drops_from": sorted(set(dropped_by.get(r[0], []))),
    } for r in con.execute(
        "SELECT id, name, description, cost, members, stackable, tradeable, wearpos, weight, ops"
        " FROM items ORDER BY name")]

    npcs = [{
        "id": r[0], "name": r[1], "desc": r[2],
        "level": r[3] if r[3] not in (None, "", "hide") else None,
        "ops": r[4], "drops": drops.get(r[0], []),
    } for r in con.execute(
        "SELECT id, name, description, visible_level, ops FROM npcs ORDER BY name")]

    objects = [{"id": r[0], "name": r[1], "desc": r[2], "size": r[3], "ops": r[4]}
               for r in con.execute(
                   "SELECT id, name, description, size, ops FROM objects"
                   " WHERE name IS NOT NULL ORDER BY name")]

    shops = []
    for r in con.execute("SELECT id, size, restock FROM shops ORDER BY id"):
        shops.append({"id": r[0], "size": r[1], "restock": r[2],
                      "stock": [{"item": s[0], "qty": s[1], "price": s[2]} for s in con.execute(
                          "SELECT item, quantity, price FROM shop_stock WHERE shop = ? ORDER BY position",
                          (r[0],))]})

    quests = []
    for r in con.execute("SELECT id, name, varps, scripts FROM quests ORDER BY name"):
        quests.append({"id": r[0], "name": r[1], "varps": r[2], "scripts": r[3],
                       "stages": [{"v": s[0], "stage": s[1], "name": s[2]} for s in con.execute(
                           "SELECT value, stage, constant FROM quest_stages WHERE quest = ?"
                           " ORDER BY value, stage", (r[0],))]})

    return {"meta": meta, "items": items, "npcs": npcs, "objects": objects,
            "shops": shops, "quests": quests}


# ---------------------------------------------------------------------------
# pages
# ---------------------------------------------------------------------------

def item_page(r: dict, root: str) -> tuple[str, str, dict]:
    body = [
        f'<div class="crumbs"><a href="{root}/index.html">home</a> / items / {esc(r["name"])}</div>',
        f"<h1>{esc(r['name'])}</h1>",
        f'<p class="muted">{esc(r["desc"] or "")}</p>' if r["desc"] else "",
        facts([
            f"<b>{r['cost']:,}</b> gp" if r["cost"] else "",
            "members" if r["members"] else "free to play",
            f"slot <b>{esc(r['slot'])}</b>" if r["slot"] else "",
            f"weight <b>{esc(r['weight'])}</b>" if r["weight"] else "",
            "stackable" if r["stackable"] else "",
            "untradeable" if r["tradeable"] is False else "",
        ]),
    ]
    if r["reqs"]:
        rows = [[esc(x["skill"]), str(x["level"]),
                 esc(title(x["gate"])) if x["gate"] else "—"] for x in r["reqs"]]
        body.append("<h2>Required to wield</h2>" + table(["Skill", "Level", "Quest"], rows, {1}))
    if r["ops"]:
        body.append(f"<h2>Options</h2><p>{esc(r['ops'])}</p>")
    if r["drops_from"]:
        body.append("<h2>Dropped by</h2><p>" +
                    ", ".join(link("npc", n, prettify(n), root)
                              for n in r["drops_from"]) + "</p>")
    body.append(wiki_block(wiki_cached("item:" + r["id"], r["name"])))
    desc = (r["desc"] or f"{r['name']} in the Lost City January 2005 content") + \
           f" Cost {r['cost'] or 0} gp, slot {r['slot'] or 'none'}."
    ld = {"@context": "https://schema.org", "@type": "Thing",
          "name": r["name"], "description": r["desc"] or desc}
    return f"item/{r['id']}.html", "".join(body), ld, desc


def npc_page(r: dict, root: str) -> tuple[str, str, dict]:
    body = [
        f'<div class="crumbs"><a href="{root}/index.html">home</a> / npcs / {esc(r["name"] or r["id"])}</div>',
        f"<h1>{esc(r['name'] or r['id'])}</h1>",
        f'<p class="muted">{esc(r["desc"] or "")}</p>' if r["desc"] else "",
        facts([f"combat level <b>{esc(r['level'])}</b>" if r["level"] else "no level shown",
               esc(r["ops"]) if r["ops"] else ""]),
    ]
    if r["drops"]:
        rows = [[link("item", d["item"], prettify(d["item"]), root),
                 esc(d["qty"]), esc(d["rate"])] for d in r["drops"]]
        body.append("<h2>Drops</h2>" + table(["Item", "Qty", "Chance"], rows, {1, 2}))
    body.append(wiki_block(wiki_cached("npc:" + r["id"], r["name"] or r["id"])))
    ld = {"@context": "https://schema.org", "@type": "Thing",
          "name": r["name"] or r["id"], "description": r["desc"] or "NPC"}
    desc = f"{r['name']}: combat level {r['level'] or 'n/a'}, {len(r['drops'])} drops."
    return f"npc/{r['id']}.html", "".join(body), ld, desc


def quest_page(r: dict, root: str) -> tuple[str, str, dict]:
    label = r["name"] or r["id"]
    body = [
        f'<div class="crumbs"><a href="{root}/index.html">home</a> / quests / {esc(label)}</div>',
        f"<h1>{esc(label)}</h1>",
        f'<p class="muted">{esc(r["id"])} · {r["scripts"]} scripts'
        + (f" · {esc(r['varps'])}" if r["varps"] else "") + "</p>",
    ]
    if r["stages"]:
        rows = [[str(s["v"]), esc(title(s["stage"])), f'<span class="muted">{esc(s["name"])}</span>']
                for s in r["stages"]]
        body.append("<h2>Stages</h2>" + table(["Value", "Stage", "Constant"], rows, {0}))
    body.append(wiki_block(wiki_cached("quest:" + r["id"], label)))
    ld = {"@context": "https://schema.org", "@type": "Thing", "name": label}
    return f"quest/{r['id']}.html", "".join(body), ld


def shop_page(r: dict, root: str) -> tuple[str, str, dict]:
    body = [
        f'<div class="crumbs"><a href="{root}/index.html">home</a> / shops / {esc(r["id"])}</div>',
        f"<h1>{esc(r['id'])}</h1>",
        facts([f"{len(r['stock'])} lines", "restock" if r["restock"] else "",
               f"size {esc(r['size'])}" if r["size"] else ""]),
    ]
    if r["stock"]:
        rows = [[link("item", s["item"], prettify(s["item"]), root),
                 esc(s["qty"]), esc(s["price"])] for s in r["stock"]]
        body.append("<h2>Stock</h2>" + table(["Item", "Qty", "Price"], rows, {1, 2}))
    ld = {"@context": "https://schema.org", "@type": "Thing", "name": r["id"]}
    return f"shop/{r['id']}.html", "".join(body), ld


def object_page(r: dict, root: str) -> tuple[str, str, dict]:
    body = [
        f'<div class="crumbs"><a href="{root}/index.html">home</a> / objects / {esc(r["name"])}</div>',
        f"<h1>{esc(r['name'])}</h1>",
        f'<p class="muted">{esc(r["desc"] or "")}</p>' if r["desc"] else "",
        facts([f"size <b>{esc(r['size'])}</b>" if r["size"] else "",
               esc(r["ops"]) if r["ops"] else ""]),
    ]
    ld = {"@context": "https://schema.org", "@type": "Thing", "name": r["name"]}
    return f"object/{r['id']}.html", "".join(body), ld


def index_page(data: dict, root: str) -> str:
    counts = [
        ("item", "items", len(data["items"])), ("npc", "npcs", len(data["npcs"])),
        ("quest", "quests", len(data["quests"])), ("shop", "shops", len(data["shops"])),
        ("object", "objects", len(data["objects"])),
    ]
    body = [
        "<h1>2004scape archive</h1>",
        '<p class="muted">Item stats, shops, drop rates, wield requirements and quest stages, '
        "extracted from the Lost City content repository. January 17, 2005 edition.</p>",
        '<input id="q" type="search" placeholder="Search items, NPCs, quests, shops, objects" '
        'autocomplete="off">',
        '<div id="hits"></div>',
        "<h2>Browse</h2>",
        '<ul class="facts">' + "".join(
            f'<li><a href="{root}/browse/{slug}.html">{label} ({n:,})</a></li>'
            for slug, label, n in counts) + "</ul>",
        "<h2>For machines</h2>",
        f'<p>Compact index: <a href="{root}/data/search.json">search.json</a> · '
        f'whole dataset: <a href="{root}/data/archive.json">archive.json</a> · '
        f'agent guide: <a href="{root}/llms.txt">llms.txt</a> · '
        f'<a href="{root}/sitemap.xml">sitemap.xml</a></p>',
    ]
    return "index.html", "".join(body), {"@context": "https://schema.org",
                                         "@type": "Dataset", "name": "2004scape archive"}


def browse_page(kind: str, rows: list[dict], root: str) -> tuple[str, str, dict]:
    letters: dict[str, list[str]] = {}
    for r in rows:
        label = r.get("name") or r["id"]
        key = label[:1].upper() if label and label[0].isalpha() else "#"
        letters.setdefault(key, []).append(
            f'<a href="{root}/{kind}/{r["id"]}.html">{esc(label)}</a>')
    body = [f'<div class="crumbs"><a href="{root}/index.html">home</a> / browse / {kind}</div>',
            f"<h1>{kind.title()}</h1>",
            f'<p class="muted">{len(rows):,} entries, alphabetical</p>']
    for key in sorted(letters):
        body.append(f"<h2>{key}</h2><p class=\"cols\">" + " · ".join(letters[key]) + "</p>")
    return f"browse/{kind}.html", "".join(body), {"@context": "https://schema.org", "@type": "CollectionPage",
                                                   "name": f"2004scape archive {kind}"}


# ---------------------------------------------------------------------------
# build
# ---------------------------------------------------------------------------


def standalone(data: dict) -> str:
    """One file with everything inlined: works from a USB stick with no server."""
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    counts = ", ".join(f"{len(data[k]):,} {k}" for k in ("items", "npcs", "objects", "shops", "quests"))
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>2004scape archive (single file)</title>
<style>{STYLE}</style>
</head>
<body>
<header class="site">
  <span class="brand">2004scape archive</span>
  <div class="sub">single-file copy ? {esc(data["meta"].get("edition", ""))}</div>
</header>
<main>
<h1>2004scape archive</h1>
<p class="muted">Everything in one file: {counts}. Search below; no server, no network.</p>
<input id="q" type="search" placeholder="Search items, NPCs, quests, shops, objects" autocomplete="off" autofocus>
<div id="hits"></div>
<div id="view"></div>
</main>
<script>window.ARCHIVE_DATA={payload};</script>
<script>{STANDALONE_JS}</script>
</body>
</html>
"""


def build(out: Path, data: dict, base_url: str) -> None:
    (out / "assets").mkdir(parents=True, exist_ok=True)
    (out / "data").mkdir(parents=True, exist_ok=True)
    (out / "assets" / "style.css").write_text(STYLE, encoding="utf-8")
    (out / "assets" / "search.js").write_text(SEARCH_JS, encoding="utf-8")

    # search index: [kind, id, name]
    rows = []
    for kind, key in (("item", "items"), ("npc", "npcs"), ("quest", "quests"),
                      ("shop", "shops"), ("object", "objects")):
        for r in data[key]:
            rows.append([kind, r["id"], r.get("name") or title(r["id"])])
    search_json = json.dumps(rows, ensure_ascii=False, separators=(",", ":"))
    (out / "data" / "search.json").write_text(search_json, encoding="utf-8")
    (out / "assets" / "search-data.js").write_text(
        "window.ARCHIVE_SEARCH=" + search_json.replace("</", "<\\/") + ";\n", encoding="utf-8")
    (out / "data" / "archive.json").write_text(
        json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    VALID["item"] = {r["id"] for r in data["items"]}
    VALID["npc"] = {r["id"] for r in data["npcs"]}
    VALID["quest"] = {r["id"] for r in data["quests"]}
    VALID["shop"] = {r["id"] for r in data["shops"]}
    VALID["object"] = {r["id"] for r in data["objects"]}

    written = 0
    site_root = ".."

    def write_page(rel: str, title_text: str, body: str, ld: dict, description: str = "") -> None:
        nonlocal written
        path = out / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        depth_root = "/".join([".."] * (len(Path(rel).parts) - 1)) or "."
        path.write_text(page(title_text, body, base=base_url, root=depth_root,
                             description=description, jsonld=ld), encoding="utf-8")
        written += 1

    # landing
    index_rel, index_body, index_ld = index_page(data, ".")
    landing = page("2004scape archive", index_body, base=base_url, root=".",
                   description="Offline archive for the 2004scape Lost City servers: items, NPCs, "
                               "drops, shops and quests from the January 2005 content.",
                   jsonld=index_ld)
    landing = landing.replace(
        "</body>",
        '<script src="./assets/search-data.js"></script>\n'
        '<script src="./assets/search.js"></script>\n</body>')
    (out / "index.html").write_text(landing, encoding="utf-8")
    (out / "standalone.html").write_text(standalone(data), encoding="utf-8")
    written += 1

    for r in data["items"]:
        rel, body, ld, desc = item_page(r, site_root)
        write_page(rel, f"{r['name']} — 2004scape archive", body, ld, desc)
    for r in data["npcs"]:
        rel, body, ld, desc = npc_page(r, site_root)
        write_page(rel, f"{r['name'] or r['id']} — 2004scape archive", body, ld, desc)
    for r in data["quests"]:
        rel, body, ld = quest_page(r, site_root)
        write_page(rel, f"{r['name'] or r['id']} — 2004scape archive", body, ld)
    for r in data["shops"]:
        rel, body, ld = shop_page(r, site_root)
        write_page(rel, f"{r['id']} — 2004scape archive", body, ld)
    for r in data["objects"]:
        rel, body, ld = object_page(r, site_root)
        write_page(rel, f"{r['name']} — 2004scape archive", body, ld)

    for kind, key in (("item", "items"), ("npc", "npcs"), ("quest", "quests"),
                      ("shop", "shops"), ("object", "objects")):
        rel, body, ld = browse_page(kind, data[key], site_root)
        write_page(rel, f"{kind.title()} index — 2004scape archive", body, ld)

    # llms.txt: what the site is, what the data is, where the machine files are
    meta = data["meta"]
    llms = f"""# 2004scape archive

> Item, NPC, shop, drop and quest data for the 2004-era RuneScape preserved by Lost City
> (2004scape, content revision 289, edition: {meta.get('edition', 'unknown')}).

The facts are extracted from the server content repository, not from a wiki, so they match
the revision the servers run. A second layer of 2004-era wiki prose (cutoff 6 December 2004)
is available through the local retrieval tool in `era-wiki/`.

## Machine-readable data

- [{base_url}/data/archive.json]({base_url}/data/archive.json): the whole dataset as JSON,
  keys `meta`, `items`, `npcs`, `objects`, `shops`, `quests`.
- [{base_url}/data/search.json]({base_url}/data/search.json): compact `[kind, id, name]`
  index for lookup.
- Entity pages are plain HTML with the content in the document, no client rendering:
  `{base_url}/item/<id>.html`, `/npc/<id>.html`, `/quest/<id>.html`,
  `/shop/<id>.html`, `/object/<id>.html`.
- For structured queries there is also a local JSON endpoint and an MCP server in the
  repository under `archive/`.

## What the data means

- `items`: name, examine text, base cost in coins, members flag, worn slot, weight,
  stackable and tradeable flags, shop options, wield requirements (skill, level, quest gate),
  and the NPCs that drop it.
- `drops`: each row is one branch of a drop table. `piece/denominator` is the real chance,
  already differenced against the previous threshold in the chain, so `1/128` is a true
  probability rather than a cumulative cutoff.
- `npcs`: name, examine text, shown combat level, options, and drop rows.
- `shops` / `shop_stock`: shop inventories with quantity and price per line.
- `quests` / `quest_stages`: quest ids, varps, and the stage constants that track progress.

## Counts

{len(data['items']):,} items, {len(data['npcs']):,} NPCs, {len(data['objects']):,} objects,
{len(data['shops']):,} shops, {len(data['quests']):,} quests.

## Boundaries

- Edition: {meta.get('edition', 'unknown')}; content commit {meta.get('commit', 'unknown')}.
- NPC combat stats live in engine parameters, not configs, so they are absent.
- Config merge order approximates the official build order.
- Facts are derived from Jagex game data republished for historical preservation; no assets
  are included. Non-commercial use.
"""
    (out / "llms.txt").write_text(llms, encoding="utf-8")

    (out / "robots.txt").write_text(
        "User-agent: *\nAllow: /\nSitemap: " + base_url.rstrip("/") + "/sitemap.xml\n",
        encoding="utf-8")

    pages = sorted(p.relative_to(out).as_posix() for p in out.rglob("*.html"))
    urls = "".join(
        f"<url><loc>{base_url.rstrip('/')}/{p}</loc></url>\n" for p in pages)
    (out / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + urls + "</urlset>\n", encoding="utf-8")

    print(f"{written:,} html pages, {len(pages):,} in sitemap, "
          f"{sum(f.stat().st_size for f in out.rglob('*') if f.is_file()) / 1048576:.1f} MB in {out}")


def main() -> int:
    ap = argparse.ArgumentParser(description="Build the archive site")
    ap.add_argument("--out", type=Path, default=HERE.parent / "docs")
    ap.add_argument("--db", type=Path, default=DB)
    ap.add_argument("--base-url", default="https://benzymee.github.io/2004-OSRS-WIKI-RAG")
    args = ap.parse_args()

    con = sqlite3.connect(args.db)
    data = load(con)
    con.close()

    if args.out.exists():
        for old in args.out.rglob("*.html"):
            old.unlink()
    args.out.mkdir(parents=True, exist_ok=True)
    build(args.out, data, args.base_url.rstrip("/"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
