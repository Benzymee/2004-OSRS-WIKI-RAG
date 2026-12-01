// Runs the 2004 archive worker in Node against the live Pages data.
// Usage: node test-local.mjs [baseUrl]
const target = process.argv[2];

globalThis.caches = {
  default: {
    _store: new Map(),
    async match(req) {
      return this._store.get(typeof req === "string" ? req : req.url);
    },
    async put(req, res) {
      this._store.set(typeof req === "string" ? req : req.url, res);
    },
  },
};

const { default: handler } = await import("./src/index.js");

async function call(path) {
  const url = target ? new URL(path, target) : new URL(path, "http://local");
  const t0 = Date.now();
  const res = await handler.fetch(new Request(url), {});
  return { status: res.status, body: await res.text(), ms: Date.now() - t0, type: res.headers.get("content-type") };
}

const checks = [
  ["health", "/v1/health"],
  ["search natural", "/v1/search?q=where%20do%20I%20get%20rune%20platebody&limit=4"],
  ["search quest", "/v1/search?q=monkey%20madness&limit=3"],
  ["item", "/v1/item?name=Rune%20platebody"],
  ["npc", "/v1/npc?name=Lesser%20demon"],
  ["quest", "/v1/quest?name=mm"],
  ["shop", "/v1/shop?name=swordshop"],
  ["page", "/v1/page?slug=Monkey_Madness_I"],
  ["missing q", "/v1/search"],
  ["bad slug", "/v1/page?slug=../etc/passwd"],
  ["unknown", "/nope"],
];

for (const [label, path] of checks) {
  const { status, body, ms, type } = await call(path);
  console.log(`\n=== ${label} -> ${status} in ${ms} ms (${type})`);
  if (path.startsWith("/v1/search")) {
    const data = JSON.parse(body);
    if (data.error) { console.log(`error: ${data.error}`); continue; }
    console.log(`count=${data.count} took_ms=${data.took_ms}`);
    for (const r of data.results) {
      console.log(`  [${r.matched}] ${r.kind} ${r.id} — ${r.title} (${r.score})`);
    }
  } else if (path.startsWith("/v1/page")) {
    console.log(body.slice(0, 180).replace(/\s+/g, " ") + ` … ${body.length} chars`);
  } else {
    console.log(body.slice(0, 320).replace(/\n\s*/g, " "));
  }
}
