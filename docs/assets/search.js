(function () {
  const q = document.getElementById('q');
  if (!q) return;
  const hits = document.getElementById('hits');
  const base = document.body.dataset.base || '.';
  let index = null, loading = null;

  function load() {
    if (index) return Promise.resolve(index);
    if (!loading) {
      loading = fetch(base + '/data/search.json')
        .then(r => r.json())
        .then(rows => (index = rows))
        .catch(() => (index = []));
    }
    return loading;
  }

  function render(rows, text) {
    hits.innerHTML = '';
    if (!text) return;
    if (!rows.length) { hits.innerHTML = '<p class="muted">No matches.</p>'; return; }
    const frag = document.createDocumentFragment();
    rows.slice(0, 60).forEach(r => {
      const a = document.createElement('a');
      a.className = 'hit';
      a.href = base + '/' + r[0] + '/' + r[1] + '.html';
      a.innerHTML = '<span>' + r[2].replace(/[&<>]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;'}[c])) + '</span>' +
                    '<span class="k">' + r[0] + '</span>';
      frag.appendChild(a);
    });
    hits.appendChild(frag);
  }

  q.addEventListener('input', () => {
    const text = q.value.trim().toLowerCase();
    if (!text) { hits.innerHTML = ''; return; }
    load().then(rows => {
      const matches = rows.filter(r => r[2].toLowerCase().includes(text) || r[1].includes(text));
      render(matches, text);
    });
  });
})();
