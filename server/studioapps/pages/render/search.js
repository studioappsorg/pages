/* Pages: site search (0.20).
   The site's index (_ps/search.json) is loaded the first time someone searches, then looked
   through here, in the browser. Every word must be found; titles count for most. The query is
   kept in the address (?q=…), so a search can be shared, bookmarked and gone back to. */
(function () {
  var me = document.currentScript;
  var base = me && me.src ? me.src.replace(/_ps\/search\.js(\?.*)?$/, '') : '/';
  var index = null;

  function fold(s) {
    s = String(s || '').toLowerCase();
    return s.normalize ? s.normalize('NFD').replace(/[̀-ͯ]/g, '') : s;
  }
  function words(q) { return fold(q).split(/[^\p{L}\p{N}]+/u).filter(function (w) { return w.length > 0; }); }

  function load() {
    if (!index) {
      index = fetch(base + '_ps/search.json', { credentials: 'same-origin', cache: 'no-cache' })
        .then(function (r) { if (!r.ok) throw new Error('search ' + r.status); return r.json(); })
        .then(function (data) {
          return (data.pages || []).map(function (p) {
            return { url: base + (p.u || ''), title: p.t || '', desc: p.d || '', text: p.x || '',
                     ft: fold(p.t), fd: fold(p.d), fx: fold(p.x) };
          });
        });
      index.catch(function () { index = null; });
    }
    return index;
  }

  function count(hay, needle) {
    var n = 0, at = hay.indexOf(needle);
    while (at !== -1 && n < 20) { n++; at = hay.indexOf(needle, at + needle.length); }
    return n;
  }

  function find(pages, terms) {
    var found = [];
    pages.forEach(function (p, order) {
      var score = 0;
      for (var i = 0; i < terms.length; i++) {
        var t = terms[i], inTitle = p.ft.indexOf(t) !== -1, inDesc = p.fd.indexOf(t) !== -1, n = count(p.fx, t);
        if (!inTitle && !inDesc && !n) return;
        score += (inTitle ? 10 : 0) + (inDesc ? 3 : 0) + Math.min(n, 10);
      }
      found.push({ page: p, score: score, order: order });
    });
    found.sort(function (a, b) { return b.score - a.score || a.order - b.order; });
    return found;
  }

  /* A short passage around the first word found, with the words marked. */
  function excerpt(p, terms) {
    var at = -1;
    for (var i = 0; i < terms.length && at === -1; i++) at = p.fx.indexOf(terms[i]);
    if (at === -1) return { text: p.desc, from: 0 };
    var start = Math.max(0, at - 70), end = Math.min(p.text.length, at + 150);
    if (start > 0) start = p.text.indexOf(' ', start) + 1 || start;
    if (end < p.text.length) end = p.text.lastIndexOf(' ', end) > at ? p.text.lastIndexOf(' ', end) : end;
    return { text: (start > 0 ? '…' : '') + p.text.slice(start, end) + (end < p.text.length ? '…' : '') };
  }

  function marked(text, terms) {
    var frag = document.createDocumentFragment(), folded = fold(text), pos = 0;
    while (pos < text.length) {
      var next = -1, len = 0;
      terms.forEach(function (t) {
        var at = folded.indexOf(t, pos);
        if (at !== -1 && (next === -1 || at < next)) { next = at; len = t.length; }
      });
      if (next === -1) break;
      if (next > pos) frag.appendChild(document.createTextNode(text.slice(pos, next)));
      var m = document.createElement('mark');
      m.textContent = text.slice(next, next + len);
      frag.appendChild(m);
      pos = next + len;
    }
    if (pos < text.length) frag.appendChild(document.createTextNode(text.slice(pos)));
    return frag;
  }

  function setup(box) {
    var form = box.querySelector('form'), input = box.querySelector('input[type="search"]');
    var status = box.querySelector('.search__status'), list = box.querySelector('.search__results');
    if (!form || !input || !status || !list) return;
    var limit = parseInt(box.getAttribute('data-limit'), 10) || 10;
    var empty = box.getAttribute('data-empty') || 'Nothing found.';
    var timer = 0, last = null;

    function show(q, keep) {
      var terms = words(q);
      if (keep) {
        var url = new URL(location.href);
        if (q.trim()) url.searchParams.set('q', q.trim()); else url.searchParams.delete('q');
        history.replaceState(history.state, '', url.toString());
      }
      if (!terms.length) { list.replaceChildren(); status.textContent = ''; last = null; return; }
      var asked = terms.join(' ');
      if (asked === last) return;
      last = asked;
      load().then(function (pages) {
        if (last !== asked) return;
        var found = find(pages, terms);
        list.replaceChildren();
        status.textContent = found.length
          ? (found.length === 1 ? '1 result' : found.length + ' results') + (found.length > limit ? ', showing the first ' + limit : '')
          : empty;
        found.slice(0, limit).forEach(function (f) {
          var li = document.createElement('li'), a = document.createElement('a'), p = document.createElement('p');
          li.className = 'search__hit';
          a.href = f.page.url;
          a.className = 'search__title';
          a.appendChild(marked(f.page.title || f.page.url, terms));
          p.className = 'search__excerpt';
          p.appendChild(marked(excerpt(f.page, terms).text, terms));
          li.appendChild(a);
          li.appendChild(p);
          list.appendChild(li);
        });
      }, function () {
        last = null;
        status.textContent = 'Search isn’t available just now. Try again in a moment.';
      });
    }

    form.addEventListener('submit', function (e) { e.preventDefault(); clearTimeout(timer); show(input.value, true); });
    input.addEventListener('input', function () {
      clearTimeout(timer);
      timer = setTimeout(function () { show(input.value, true); }, 200);
    });
    input.addEventListener('focus', function () { load(); }, { once: true });
    var q = new URLSearchParams(location.search).get('q');
    if (q) { input.value = q; show(q, false); }
  }

  document.querySelectorAll('[data-ps-search]').forEach(setup);
})();
