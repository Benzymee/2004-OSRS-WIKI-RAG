#!/usr/bin/env python3
"""Generate a self-contained, offline, searchable site from the archive database.

    python build_site.py            # writes ../docs/index.html

The output is a single `index.html` with the data embedded, so it works from a
plain file:// double-click and can be published to GitHub Pages unchanged.
"""
from __future__ import annotations

import argparse
import html
import json
import sqlite3
from pathlib import Path

HERE = Path(__file__).resolve().parent
DB = HERE / "2004scape_content.sqlite3"

EXCERPT = 320


def wiki_excerpt(name: str) -> dict | None:
    try:
        import wikilink
    except ImportError:
        return None
    if not wikilink.available() or not name:
        return None
    title = wikilink.resolve(name)
    if not title:
        return None
    return {"title": title, "text": wikilink.excerpt(title, EXCERPT)}


def load(con: sqlite3.Connection) -> dict:
    meta = dict(con.execute("SELECT key, value FROM meta").fetchall())

    reqs: dict[str, list] = {}
    for r in con.execute("SELECT item, skill, level, quest_gate FROM equip_requirements"):
        reqs.setdefault(r[0], []).append(
            {"skill": r[1], "level": r[2], "gate": r[3]})

    drops: dict[str, list] = {}
    for r in con.execute(
            "SELECT npc, item, quantity, piece, denominator FROM drops ORDER BY threshold"):
        rate = f"{r[3]}/{r[4]}" if r[3] and r[4] else "always"
        drops.setdefault(r[0], []).append(
            {"item": r[1], "qty": r[2], "rate": rate})

    dropped_by: dict[str, list] = {}
    for npc, items in drops.items():
        for d in items:
            dropped_by.setdefault(d["item"], []).append(npc)

    items = []
    for r in con.execute("SELECT id, name, description, cost, members, stackable, tradeable,"
                         " wearpos, weight, ops FROM items ORDER BY name"):
        items.append({
            "id": r[0], "name": r[1], "desc": r[2], "cost": r[3], "members": r[4],
            "stackable": r[5], "tradeable": r[6], "slot": r[7], "weight": r[8],
            "ops": r[9], "reqs": reqs.get(r[0], []),
            "drops_from": sorted(set(dropped_by.get(r[0], []))),
            "wiki": wiki_excerpt(r[1] or r[0]),
        })

    npcs = []
    for r in con.execute("SELECT id, name, description, visible_level, ops FROM npcs ORDER BY name"):
        level = r[3] if r[3] not in (None, "", "hide") else None
        npcs.append({"id": r[0], "name": r[1], "desc": r[2], "level": level,
                     "ops": r[4], "drops": drops.get(r[0], []),
                     "wiki": wiki_excerpt(r[1] or r[0])})

    objects = []
    for r in con.execute("SELECT id, name, description, size, ops FROM objects WHERE name IS NOT NULL ORDER BY name"):
        objects.append({"id": r[0], "name": r[1], "desc": r[2], "size": r[3], "ops": r[4]})

    shops = []
    for r in con.execute("SELECT id, size, restock FROM shops ORDER BY id"):
        stock = [{"item": s[0], "qty": s[1], "price": s[2]} for s in con.execute(
            "SELECT item, quantity, price FROM shop_stock WHERE shop = ? ORDER BY position", (r[0],))]
        shops.append({"id": r[0], "size": r[1], "restock": r[2], "stock": stock})

    quests = []
    for r in con.execute("SELECT id, name, varps, scripts FROM quests ORDER BY name"):
        stages = [{"v": s[0], "stage": s[1], "name": s[2]} for s in con.execute(
            "SELECT value, stage, constant FROM quest_stages WHERE quest = ? ORDER BY value, stage", (r[0],))]
        quests.append({"id": r[0], "name": r[1], "varps": r[2], "scripts": r[3],
                       "stages": stages, "wiki": wiki_excerpt(r[1] or r[0])})

    return {"meta": meta, "items": items, "npcs": npcs, "objects": objects,
            "shops": shops, "quests": quests}


PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>2004scape archive</title>
<style>
:root{--bg:#15171a;--panel:#1d2024;--line:#2b3036;--text:#e6e6e6;--dim:#9aa3ad;--accent:#c8a24a;--good:#6fbf73}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font:15px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
header{padding:18px 20px 10px;border-bottom:1px solid var(--line)}
h1{margin:0;font-size:19px;letter-spacing:.2px}
.sub{color:var(--dim);font-size:12.5px;margin-top:3px}
main{display:grid;grid-template-columns:320px 1fr;gap:0;min-height:calc(100vh - 74px)}
#side{border-right:1px solid var(--line);padding:14px;display:flex;flex-direction:column;gap:10px}
input{width:100%;padding:9px 11px;border-radius:7px;border:1px solid var(--line);background:#101214;color:var(--text);font-size:14px}
input:focus{outline:1px solid var(--accent);border-color:var(--accent)}
.tabs{display:flex;flex-wrap:wrap;gap:6px}
.tab{padding:4px 9px;border:1px solid var(--line);border-radius:20px;background:#101214;color:var(--dim);font-size:12px;cursor:pointer}
.tab[aria-pressed=true]{color:#15171a;background:var(--accent);border-color:var(--accent)}
#hits{overflow:auto;flex:1}
.hit{padding:7px 9px;border-radius:6px;cursor:pointer;display:flex;justify-content:space-between;gap:8px;font-size:13.5px}
.hit:hover,.hit.on{background:var(--panel)}
.hit .k{color:var(--dim);font-size:11px;text-transform:uppercase;letter-spacing:.5px;padding-top:2px}
#view{padding:20px 24px;overflow:auto}
#view h2{margin:0 0 2px;font-size:22px}
.muted{color:var(--dim)}
.facts{display:flex;flex-wrap:wrap;gap:8px;margin:10px 0 14px}
.fact{border:1px solid var(--line);border-radius:6px;padding:3px 8px;font-size:12.5px;color:var(--dim)}
.fact b{color:var(--text);font-weight:600}
h3{margin:20px 0 8px;font-size:13px;text-transform:uppercase;letter-spacing:.7px;color:var(--dim)}
table{border-collapse:collapse;width:100%;max-width:720px;font-size:13.5px}
td,th{padding:5px 8px;border-bottom:1px solid var(--line);text-align:left}
th{color:var(--dim);font-weight:500;font-size:11.5px;text-transform:uppercase;letter-spacing:.5px}
td.n{text-align:right;font-variant-numeric:tabular-nums;color:var(--accent)}
a{color:var(--accent);text-decoration:none;cursor:pointer}
a:hover{text-decoration:underline}
.excerpt{max-width:720px;color:#cfd5db;border-left:2px solid var(--line);padding-left:12px;margin:8px 0}
.empty{color:var(--dim);margin-top:40px}
@media(max-width:760px){main{grid-template-columns:1fr}#side{border-right:0;border-bottom:1px solid var(--line);max-height:44vh}#hits{max-height:24vh}}
</style>
</head>
<body>
<header>
  <h1>2004scape archive</h1>
  <div class="sub" id="edition"></div>
</header>
<main>
  <div id="side">
    <input id="q" placeholder="Search items, NPCs, quests, shops..." autocomplete="off" autofocus>
    <div class="tabs" id="tabs"></div>
    <div id="hits"></div>
  </div>
  <div id="view"><div class="empty">Search or pick a category to start.</div></div>
</main>
<script id="data" type="application/json">__DATA__</script>
<script>
const DATA = JSON.parse(document.getElementById('data').textContent);
const KINDS = ['item','npc','quest','shop','object'];
const byKind = {item:DATA.items, npc:DATA.npcs, quest:DATA.quests, shop:DATA.shops, object:DATA.objects};
const label = k => ({item:'Items',npc:'NPCs',quest:'Quests',shop:'Shops',object:'Objects'})[k];
let active = 'item', selected = null;

document.getElementById('edition').textContent =
  (DATA.meta.edition || '') + (DATA.meta.commit ? '  ·  content ' + DATA.meta.commit.slice(0,7) : '') +
  '  ·  ' + DATA.items.length + ' items, ' + DATA.npcs.length + ' NPCs, ' + DATA.quests.length + ' quests';

const tabs = document.getElementById('tabs');
KINDS.forEach(k => {
  const b = document.createElement('button');
  b.className = 'tab'; b.textContent = label(k); b.dataset.kind = k;
  b.setAttribute('aria-pressed', String(k === active));
  b.onclick = () => { active = k; syncTabs(); run(); };
  tabs.appendChild(b);
});
function syncTabs(){ [...tabs.children].forEach(b => b.setAttribute('aria-pressed', String(b.dataset.kind === active))); }

const q = document.getElementById('q'), hits = document.getElementById('hits'), view = document.getElementById('view');
q.addEventListener('input', run);

function search(kind, text, limit){
  const rows = byKind[kind], out = [];
  const t = text.toLowerCase();
  for (const r of rows){
    const name = (r.name || r.id || '').toLowerCase();
    const id = (r.id || '').toLowerCase();
    if (!t || name.includes(t) || id.includes(t)){
      out.push(r);
      if (out.length >= limit) break;
    }
  }
  return out;
}

function run(){
  const text = q.value.trim();
  const rows = text ? search(active, text, 400) : byKind[active].slice(0, 400);
  hits.innerHTML = '';
  if (!rows.length){ hits.innerHTML = '<div class="empty">No matches.</div>'; return; }
  const frag = document.createDocumentFragment();
  rows.forEach(r => {
    const d = document.createElement('div');
    d.className = 'hit';
    d.innerHTML = '<span>' + esc(r.name || r.id) + '</span><span class="k">' + label(active).slice(0,-1) + '</span>';
    d.onclick = () => { selected = r; [...hits.children].forEach(c => c.classList.remove('on')); d.classList.add('on'); render(r, active); };
    frag.appendChild(d);
  });
  hits.appendChild(frag);
  if (!text && rows.length) { const first = hits.firstChild; first.classList.add('on'); selected = rows[0]; render(rows[0], active); }
}

function esc(s){ return String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c])); }
function facts(list){ return list.filter(Boolean).map(f => '<span class="fact">' + f + '</span>').join(''); }
function link(name, kind){ return '<a data-goto="' + esc(name) + '" data-kind="' + kind + '">' + esc(name) + '</a>'; }

view.addEventListener('click', e => {
  const a = e.target.closest('[data-goto]');
  if (!a) return;
  const kind = a.dataset.kind, name = a.dataset.goto;
  active = kind; syncTabs();
  const rows = search(kind, name, 400);
  const found = rows.find(r => (r.name || r.id) === name) || rows[0];
  if (found){ selected = found; render(found, kind); }
});

function render(r, kind){
  if (kind === 'item') return renderItem(r);
  if (kind === 'npc') return renderNpc(r);
  if (kind === 'quest') return renderQuest(r);
  if (kind === 'shop') return renderShop(r);
  return renderObject(r);
}

function wikiBlock(w){
  return w && w.text ? '<h3>From the era wiki</h3><p class="excerpt">' + esc(w.text) + '</p>' : '';
}

function renderItem(r){
  let h = '<h2>' + esc(r.name) + '</h2><div class="muted">' + esc(r.desc || '') + '</div>';
  h += '<div class="facts">' + facts([
    r.cost ? '<b>' + r.cost.toLocaleString() + '</b> gp' : null,
    r.members ? 'members' : 'free to play',
    r.slot ? 'slot <b>' + esc(r.slot) + '</b>' : null,
    r.weight ? 'weight <b>' + esc(r.weight) + '</b>' : null,
    r.stackable ? 'stackable' : null,
    r.tradeable === false ? 'untradeable' : null,
  ]) + '</div>';
  if (r.reqs.length){
    h += '<h3>Required to wield</h3><table>';
    r.reqs.forEach(x => h += '<tr><td>' + esc(x.skill) + ' <b>' + x.level + '</b>' + (x.gate ? ' after ' + esc(title(x.gate)) : '') + '</td></tr>');
    h += '</table>';
  }
  if (r.drops_from.length){
    h += '<h3>Dropped by</h3><p>' + r.drops_from.map(n => link(n, 'npc')).join(', ') + '</p>';
  }
  h += wikiBlock(r.wiki);
  view.innerHTML = h;
}

function renderNpc(r){
  let h = '<h2>' + esc(r.name || r.id) + '</h2><div class="muted">' + esc(r.desc || '') + '</div>';
  h += '<div class="facts">' + facts([r.level ? 'combat level <b>' + esc(r.level) + '</b>' : 'no level shown', r.ops ? esc(r.ops) : null]) + '</div>';
  if (r.drops.length){
    h += '<h3>Drops</h3><table><tr><th>Item</th><th class="n">Qty</th><th class="n">Chance</th></tr>';
    r.drops.forEach(d => h += '<tr><td>' + link(d.item, 'item') + '</td><td class="n">' + esc(d.qty) + '</td><td class="n">' + esc(d.rate) + '</td></tr>');
    h += '</table>';
  }
  h += wikiBlock(r.wiki);
  view.innerHTML = h;
}

function renderQuest(r){
  let h = '<h2>' + esc(r.name || r.id) + '</h2><div class="muted">' + esc(r.id) + ' · ' + r.scripts + ' scripts' + (r.varps ? ' · ' + esc(r.varps) : '') + '</div>';
  if (r.stages.length){
    h += '<h3>Stages</h3><table><tr><th class="n">Value</th><th>Stage</th><th>Constant</th></tr>';
    r.stages.forEach(s => h += '<tr><td class="n">' + s.v + '</td><td>' + esc(title(s.stage)) + '</td><td class="muted">' + esc(s.name) + '</td></tr>');
    h += '</table>';
  }
  h += wikiBlock(r.wiki);
  view.innerHTML = h;
}

function renderShop(r){
  let h = '<h2>' + esc(r.id) + '</h2><div class="muted">shop · ' + r.stock.length + ' lines' + (r.restock ? ' · restock' : '') + '</div>';
  h += '<h3>Stock</h3><table><tr><th>Item</th><th class="n">Qty</th><th class="n">Price</th></tr>';
  r.stock.forEach(s => h += '<tr><td>' + link(s.item, 'item') + '</td><td class="n">' + esc(s.qty) + '</td><td class="n">' + esc(s.price) + '</td></tr>');
  view.innerHTML = h + '</table>';
}

function renderObject(r){
  let h = '<h2>' + esc(r.name) + '</h2><div class="muted">' + esc(r.desc || '') + '</div>';
  h += '<div class="facts">' + facts([r.size ? 'size <b>' + esc(r.size) + '</b>' : null, r.ops ? esc(r.ops) : null]) + '</div>';
  view.innerHTML = h;
}

function title(s){ return String(s).replace(/\\b\\w/g, c => c.toUpperCase()); }

syncTabs(); run();
</script>
</body>
</html>
"""


def main() -> int:
    ap = argparse.ArgumentParser(description="Build the offline archive site")
    ap.add_argument("--out", type=Path, default=HERE.parent / "docs")
    ap.add_argument("--db", type=Path, default=DB)
    args = ap.parse_args()

    con = sqlite3.connect(args.db)
    data = load(con)
    con.close()

    args.out.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    page = PAGE.replace("__DATA__", payload)
    (args.out / "index.html").write_text(page, encoding="utf-8")
    kb = len(page.encode("utf-8")) / 1024
    print(f"wrote {args.out / 'index.html'} ({kb:.0f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
