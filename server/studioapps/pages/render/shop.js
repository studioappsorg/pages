/* Pages: the shop's cart (0.47).
   "Add to cart" and the cart in the menu are ordinary links to the shop until this runs. With it,
   the cart opens over the page. Something personalised is filled in on the shop's own page, in this
   site's design, and comes back here with the cart open (0.48). What's in it is kept by the shop; this browser only remembers its
   id. Prices and totals always come from the shop, and paying happens there. */
(function () {
  var me = document.currentScript;
  var store = me && me.getAttribute('data-store');
  if (!store || !window.fetch || !window.HTMLDialogElement) return;
  var KEY = 'ps-cart:' + store, cart = null, panel, list, foot, note;

  function saved() { try { return localStorage.getItem(KEY) || ''; } catch (e) { return cart ? cart.id : ''; } }
  function save(id) { try { if (id) localStorage.setItem(KEY, id); else localStorage.removeItem(KEY); } catch (e) { /* this page only */ } }
  function el(tag, name, text) { var e = document.createElement(tag); if (name) e.className = name; if (text !== undefined) e.textContent = text; return e; }

  function ask(method, path, body) {
    return fetch(store + '/api' + path + '?lines=true', {
      method: method, credentials: 'omit', headers: body ? { 'Content-Type': 'application/json' } : {}, body: body ? JSON.stringify(body) : undefined
    }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (data) {
        if (r.ok) return data;
        var error = new Error(data.title || 'The shop is busy. Try again soon.');
        error.status = r.status;
        throw error;
      });
    }, function () { throw new Error("The shop can't be reached just now. Try again soon."); });
  }

  function count() {
    var n = cart ? cart.count : 0;
    [].forEach.call(document.querySelectorAll('[data-ps-cart]'), function (b) {
      b.setAttribute('aria-label', 'Cart, ' + n + (n === 1 ? ' item' : ' items'));
      var c = b.querySelector('.ps-cart__count');
      if (c) { c.textContent = n; c.hidden = !n; }
    });
  }
  function took(fresh) { cart = fresh; save(fresh ? fresh.id : ''); count(); if (panel && panel.open) draw(); }

  // A cart that's been paid for, or is too old, is gone: start again with a new one.
  function change(method, line) {
    var id = saved();
    var start = function () { return ask('POST', '/carts', { items: [line] }); };
    return (id ? ask(method, '/carts/' + id + '/items', line).catch(function (e) { if (e.status === 404 && method === 'POST') return start(); throw e; }) : start()).then(took);
  }

  function build() {
    panel = el('dialog', 'ps-cart-panel');
    panel.setAttribute('aria-label', 'Your cart');
    var head = el('header', 'ps-cart-panel__head');
    head.appendChild(el('h2', '', 'Your cart'));
    var close = el('button', 'ps-cart-panel__close', '\u00d7');
    close.type = 'button';
    close.setAttribute('aria-label', 'Close');
    close.addEventListener('click', function () { panel.close(); });
    head.appendChild(close);
    note = el('p', 'ps-cart-panel__note');
    note.setAttribute('role', 'status');
    list = el('ul', 'ps-cart-panel__items');
    list.setAttribute('role', 'list');
    foot = el('div', 'ps-cart-panel__foot');
    [head, note, list, foot].forEach(function (x) { panel.appendChild(x); });
    panel.addEventListener('click', function (e) { if (e.target === panel) panel.close(); });
    document.body.appendChild(panel);
  }
  function say(text) { note.textContent = text || ''; note.hidden = !text; }

  function step(item, by, sign, words) {
    var b = el('button', 'ps-cart-panel__step', sign);
    b.type = 'button';
    b.setAttribute('aria-label', words + ' ' + item.name);
    b.addEventListener('click', function () {
      say('');
      change('PUT', { product: item.product, line: item.line, quantity: item.quantity + by }).catch(function (e) { say(e.message); });
    });
    return b;
  }

  function draw() {
    list.textContent = '';
    foot.textContent = '';
    if (!cart || !cart.items.length) { list.appendChild(el('li', 'ps-cart-panel__empty', 'Your cart is empty.')); return; }
    if (cart.gone && cart.gone.length) say(cart.gone.join(', ') + (cart.gone.length === 1 ? " isn't" : " aren't") + ' for sale any more.');
    cart.items.forEach(function (item) {
      var li = el('li', 'ps-cart-panel__item');
      if (item.picture) { var img = el('img'); img.src = item.picture; img.alt = ''; li.appendChild(img); }
      var words = el('div', 'ps-cart-panel__words');
      words.appendChild(el('strong', '', item.name));
      if (item.about) words.appendChild(el('span', 'ps-cart-panel__about', item.about));
      words.appendChild(el('span', '', item.price_text));
      if (item.change) {
        var fix = el('a', 'ps-cart-panel__change', item.filled ? 'Change' : 'Fill in the details');
        fix.href = item.change;
        fix.setAttribute('aria-label', fix.textContent + ': ' + item.name);
        fix.addEventListener('click', function (e) { if (plain(e)) { e.preventDefault(); leave(item.change, false); } });
        words.appendChild(fix);
      }
      li.appendChild(words);
      var many = el('div', 'ps-cart-panel__many');
      many.appendChild(step(item, -1, item.quantity > 1 ? '\u2212' : '\u00d7', item.quantity > 1 ? 'One fewer' : 'Remove'));
      // Another of someone's report is somebody else's, so it has no + of its own.
      if (item.counted !== false) {
        many.appendChild(el('span', '', String(item.quantity)));
        many.appendChild(step(item, 1, '+', 'One more'));
      }
      li.appendChild(many);
      list.appendChild(li);
    });
    var total = el('p', 'ps-cart-panel__total');
    total.appendChild(el('span', '', 'Total'));
    total.appendChild(el('strong', '', cart.total_text));
    var go = el('a', 'ps-btn ps-btn--primary', 'Go to the checkout');
    go.href = cart.checkout + '?mode=' + mode();
    foot.appendChild(total);
    foot.appendChild(go);
  }

  function open(text) {
    if (!panel) build();
    say(text);
    draw();
    if (!panel.open) panel.showModal();
  }

  // To the shop to fill something in, and back to this page with the cart open. The word after # is
  // new each time and known only to this tab, so a link from somewhere else can't change the cart.
  function mode() { return document.documentElement.dataset.theme || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'); }
  function plain(e) { return !(e.defaultPrevented || e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey); }
  function leave(url, withCart) {
    var word = Math.random().toString(36).slice(2) + Date.now().toString(36);
    if (window.crypto && crypto.getRandomValues) word = [].map.call(crypto.getRandomValues(new Uint8Array(12)), function (b) { return ('0' + b.toString(16)).slice(-2); }).join('');
    try { sessionStorage.setItem(KEY + ':away', word); } catch (e) { /* they come back to a closed cart */ }
    var go = el('a');
    var id = saved();
    go.href = url + (url.indexOf('?') < 0 ? '?' : '&') + 'site=' + encodeURIComponent(location.origin) + '&mode=' + mode() + (withCart && id ? '&cart=' + encodeURIComponent(id) : '') +
      '&back=' + encodeURIComponent(location.href.split('#')[0] + '#' + word);
    go.referrerPolicy = 'origin';  // how the shop knows this site sent them
    document.body.appendChild(go);
    go.click();
    go.remove();
  }
  function back() {
    var word = '';
    try { word = sessionStorage.getItem(KEY + ':away') || ''; } catch (e) { /* private window */ }
    var here = location.hash.slice(1);
    if (!word || here.split('.')[0] !== word) return '';
    try { sessionStorage.removeItem(KEY + ':away'); } catch (e) { /* the same */ }
    history.replaceState(null, '', location.pathname + location.search);
    return here.slice(word.length + 1);
  }

  document.addEventListener('click', function (e) {
    if (!plain(e)) return;
    var target = e.target.closest ? e.target : null;
    var add = target && target.closest('[data-ps-add]'), show = target && target.closest('[data-ps-cart]');
    var make = target && target.closest('[data-ps-make]');
    if (make) {
      e.preventDefault();
      leave(make.href.split('?')[0], true);
    } else if (add) {
      e.preventDefault();
      if (add.getAttribute('aria-busy')) return;
      add.setAttribute('aria-busy', 'true');
      change('POST', { product: add.getAttribute('data-ps-add'), quantity: 1 }).then(function () { open(''); }, function (x) { open(x.message); })
        .then(function () { add.removeAttribute('aria-busy'); });
    } else if (show) {
      e.preventDefault();
      open('');
    }
  });

  var fresh = back();
  if (fresh) {
    save(fresh);
    ask('GET', '/carts/' + fresh).then(function (c) { took(c); open(''); }, function (e) { if (e.status === 404) took(null); });
  } else if (saved()) ask('GET', '/carts/' + saved()).then(took, function (e) { if (e.status === 404) took(null); });
})();
