/* PublishStudio: lists of posts that page in the browser (0.17).
   Page 1 is in the HTML. The posts index (_ps/posts/<collection>.json) is loaded once per visit and kept
   in sessionStorage with its version; each list filters it and cuts it into pages by its own settings,
   and draws them with its own repeated template, so every page looks like the first. */
(function () {
  var me = document.currentScript;
  var base = me && me.src ? me.src.replace(/_ps\/posts\.js(\?.*)?$/, '') : '/';
  var loading = {};

  function load(name, version) {
    var key = 'ps-posts:' + base + name;
    if (loading[key]) return loading[key];
    try {
      var kept = JSON.parse(sessionStorage.getItem(key) || 'null');
      if (kept && kept.version === version) return (loading[key] = Promise.resolve(prepared(kept)));
    } catch (e) { /* storage may be off: fetch it */ }
    loading[key] = fetch(base + '_ps/posts/' + encodeURIComponent(name) + '.json?v=' + encodeURIComponent(version), { credentials: 'same-origin' })
      .then(function (r) { if (!r.ok) throw new Error('posts ' + r.status); return r.json(); })
      .then(function (data) {
        try { sessionStorage.setItem(key, JSON.stringify(data)); } catch (e) { /* full or off */ }
        return prepared(data);
      });
    return loading[key];
  }

  /* Addresses in the index are relative to the site's root: put the site's address in front. */
  function prepared(data) {
    var urls = {};
    (data.urls || []).forEach(function (k) { urls[k] = true; });
    function fix(value, key) {
      if (typeof value === 'string') {
        return urls[key] && value && !/^([a-z][a-z0-9+.-]*:|\/|#|\?)/i.test(value) ? base + value : value;
      }
      if (Array.isArray(value)) return value.map(function (v) { return fix(v, key); });
      if (value && typeof value === 'object') {
        var out = {};
        Object.keys(value).forEach(function (k) { out[k] = fix(value[k], k); });
        return out;
      }
      return value;
    }
    return { version: data.version, posts: (data.posts || []).map(function (p) { return fix(p, ''); }) };
  }

  // ------------------------------------------------------------------ the placeholder language

  function parse(src) {
    var root = [], stack = [{ body: root }], re = /\{\{(.*?)\}\}/g, pos = 0, m;
    function target() { var top = stack[stack.length - 1]; return top.inElse ? top.otherwise : top.body; }
    while ((m = re.exec(src))) {
      if (m.index > pos) target().push({ text: src.slice(pos, m.index) });
      pos = re.lastIndex;
      var tag = m[1].trim();
      if (tag.charAt(0) === '!' || tag.charAt(0) === '>') continue; /* comments; elements aren't redrawn */
      if (tag.charAt(0) === '#') {
        var parts = tag.slice(1).split(/\s+/);
        var block = { kind: parts[0], path: parts[1] || '', body: [], otherwise: [] };
        target().push(block);
        stack.push(block);
      } else if (tag === 'else') {
        stack[stack.length - 1].inElse = true;
      } else if (tag.charAt(0) === '/') {
        if (stack.length > 1) stack.pop();
      } else {
        target().push({ path: tag });
      }
    }
    if (pos < src.length) target().push({ text: src.slice(pos) });
    return root;
  }

  function lookup(path, frames) {
    var top = frames[frames.length - 1];
    if (path.charAt(0) === '@') {
      if (top.index === undefined) return undefined;
      return { '@index': top.index, '@number': top.index + 1, '@first': top.index === 0, '@last': top.index === top.count - 1 }[path];
    }
    if (path === 'this') return top.value;
    var parts = path.split('.'), value;
    for (var i = frames.length - 1; i >= 0; i--) {
      var v = frames[i].value;
      if (v && typeof v === 'object' && parts[0] in v) { value = v[parts[0]]; break; }
      if (i === 0) return undefined;
    }
    for (var j = 1; j < parts.length; j++) value = value && typeof value === 'object' ? value[parts[j]] : undefined;
    return value;
  }

  function truthy(v) {
    if (typeof v === 'string') return v.trim() !== '';
    if (Array.isArray(v)) return v.length > 0;
    if (v && typeof v === 'object') return Object.keys(v).length > 0;
    return !!v;
  }

  function text(v) {
    if (v === null || v === undefined || typeof v === 'object') return '';
    if (v === true) return 'true';
    if (v === false) return '';
    return String(v).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#x27;');
  }

  function render(nodes, frames) {
    var out = '';
    nodes.forEach(function (n) {
      if (n.text !== undefined) out += n.text;
      else if (n.path !== undefined && !n.kind) out += text(lookup(n.path, frames));
      else if (n.kind === 'each') {
        var items = lookup(n.path, frames);
        if (Array.isArray(items) && items.length) {
          items.forEach(function (item, i) {
            frames.push({ value: item, index: i, count: items.length });
            out += render(n.body, frames);
            frames.pop();
          });
        } else out += render(n.otherwise, frames);
      } else {
        var yes = truthy(lookup(n.path, frames));
        if (n.kind === 'unless') yes = !yes;
        out += render(yes ? n.body : n.otherwise, frames);
      }
    });
    return out;
  }

  // ------------------------------------------------------------------ paging

  function numbers(page, pages) {
    var keep = [1, pages, page - 1, page, page + 1].filter(function (n, i, all) {
      return n >= 1 && n <= pages && all.indexOf(n) === i;
    }).sort(function (a, b) { return a - b; });
    var out = [];
    keep.forEach(function (n) {
      var last = out[out.length - 1];
      if (out.length && n - last === 2) out.push(n - 1);
      else if (out.length && n - last > 2) out.push(0);
      out.push(n);
    });
    return out;
  }

  function links(page, pages, mode, param) {
    function href(n) { return n === 1 ? '?' : '?' + param + '=' + n; }
    function step(n, label, rel, ok) {
      return ok ? '<a class="ps-pager__step" href="' + href(n) + '" data-page="' + n + '" rel="' + rel + '">' + label + '</a>'
                : '<span class="ps-pager__step" aria-disabled="true">' + label + '</span>';
    }
    var out = step(page - 1, '← Previous', 'prev', page > 1);
    if (mode !== 'prev-next') {
      numbers(page, pages).forEach(function (n) {
        if (n === 0) out += '<span class="ps-pager__gap" aria-hidden="true">…</span>';
        else if (n === page) out += '<span class="ps-pager__num" aria-current="page">' + n + '</span>';
        else out += '<a class="ps-pager__num" href="' + href(n) + '" data-page="' + n + '" aria-label="Page ' + n + '">' + n + '</a>';
      });
    }
    return out + step(page + 1, 'Next →', 'next', page < pages);
  }

  function matches(post, cfg) {
    if (cfg.category && String(post.category || '').trim().toLowerCase() !== cfg.category.trim().toLowerCase()) return false;
    if (cfg.tag) {
      var want = cfg.tag.trim().toLowerCase();
      var has = (post.tags || []).some(function (t) { return String(t && t.name !== undefined ? t.name : t).trim().toLowerCase() === want; });
      if (!has) return false;
    }
    return true;
  }

  var taken = {};
  /* Each list's page goes in the address under its own name, from its heading: ?all-posts=2. */
  function paramFor(cfg) {
    var name = String((cfg.outer && cfg.outer.heading) || '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 30) || 'page';
    var param = name, n = 2;
    while (taken[param]) param = name + '-' + n++;
    taken[param] = true;
    return param;
  }

  function setup(list) {
    var cfg;
    try { cfg = JSON.parse(list.getAttribute('data-ps-paging')); } catch (e) { return false; }
    if (!cfg || !cfg.perPage || !cfg.template) return false;
    var section = list.closest('.ps-section') || list.parentNode;
    var pager = section.querySelector('[data-ps-pager]');
    if (!pager) return false;
    var linksBox = pager.querySelector('.ps-pager__links');
    var status = pager.querySelector('[data-ps-status]');
    var param = paramFor(cfg);
    var tree = parse(cfg.template);
    var current = 1, pages = cfg.pages;

    function wanted() {
      var v = parseInt(new URLSearchParams(location.search).get(param) || '1', 10);
      return v > 0 ? v : 1;
    }
    function address(page) {
      var q = new URLSearchParams(location.search);
      if (page > 1) q.set(param, String(page)); else q.delete(param);
      var s = q.toString();
      return location.pathname + (s ? '?' + s : '') + location.hash;
    }
    function redrawLinks() {
      linksBox.innerHTML = links(current, pages, cfg.mode, param);
      [].forEach.call(linksBox.querySelectorAll('a[data-page]'), function (a) {
        a.setAttribute('href', address(parseInt(a.getAttribute('data-page'), 10)));
      });
    }
    function draw(page, focus) {
      return load(cfg.index, cfg.version).then(function (data) {
        var posts = data.posts.filter(function (p) { return matches(p, cfg); });
        pages = Math.max(1, Math.ceil(posts.length / cfg.perPage));
        current = Math.min(Math.max(1, page), pages);
        var shown = posts.slice((current - 1) * cfg.perPage, current * cfg.perPage);
        var outer = { value: cfg.outer || {} };
        list.innerHTML = shown.map(function (post, i) {
          return render(tree, [outer, { value: post, index: i, count: shown.length }]);
        }).join('');
        list.setAttribute('data-page', String(current));
        redrawLinks();
        if (status) status.textContent = 'Page ' + current + ' of ' + pages;
        if (focus) {
          var first = list.querySelector('h2 a, h3 a, h4 a') || list.querySelector('a[href]:not([tabindex="-1"])') || list;
          if (first === list) list.setAttribute('tabindex', '-1');
          first.focus({ preventScroll: true });
          var top = section.getBoundingClientRect().top;
          if (top < 0 || top > window.innerHeight * 0.6) section.scrollIntoView({ behavior: 'smooth', block: 'start' });
        }
      }).catch(function (e) { if (window.console) console.error('Posts:', e); });
    }

    pager.addEventListener('click', function (e) {
      var a = e.target.closest && e.target.closest('a[data-page]');
      if (!a || e.ctrlKey || e.metaKey || e.shiftKey) return;
      e.preventDefault();
      var page = parseInt(a.getAttribute('data-page'), 10);
      try { history.pushState(null, '', address(page)); } catch (err) { /* a preview frame has no address of its own */ }
      draw(page, true);
    });
    window.addEventListener('popstate', function () { if (wanted() !== current) draw(wanted(), false); });
    if (wanted() !== 1) draw(wanted(), false);
    else {
      redrawLinks();
      /* Ready before the first click. */
      (window.requestIdleCallback || function (f) { setTimeout(f, 300); })(function () { load(cfg.index, cfg.version).catch(function () {}); });
    }
    return true;
  }

  /* For tests: draw one post with a list's template, as a page after the first would. */
  window.PSPosts = { draw: function (template, outer, post, i, n) {
    return render(parse(template), [{ value: outer || {} }, { value: post, index: i || 0, count: n || 1 }]);
  } };

  function start() { [].forEach.call(document.querySelectorAll('[data-ps-paging]'), setup); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();
