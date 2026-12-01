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
