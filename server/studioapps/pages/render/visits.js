/* Pages: detailed visits, with consent (0.26).
   Asks once whether the visitor accepts a cookie, with Accept and Decline side by side; remembers
   the answer for six months (ps_consent). Only after Accept does it tell the site which page was
   opened and, as they leave it, how long it was in view. Browsers that send Global Privacy Control
   are never asked and never recorded. A link to #cookie-settings anywhere on the site opens the
   question again; Decline after Accept deletes what was recorded. */
(function () {
  var me = document.currentScript;
  var base = me && me.src ? me.src.replace(/_ps\/visits\.js(\?.*)?$/, '') : '/';
  var privacy = (me && me.getAttribute('data-privacy')) || '';
  var gpc = navigator.globalPrivacyControl === true;
  var view = null, shown = 0, since = null, started = false, bar = null;

  function answer() {
    var m = document.cookie.match(/(?:^|;\s*)ps_consent=(yes|no)(?:;|$)/);
    return m ? m[1] : '';
  }
  function remember(value) {
    document.cookie = 'ps_consent=' + value + '; Max-Age=' + 180 * 86400 + '; Path=/; SameSite=Lax' +
      (location.protocol === 'https:' ? '; Secure' : '');
  }
  function post(path, data, beacon) {
    var body = JSON.stringify(data);
    if (beacon && navigator.sendBeacon && navigator.sendBeacon(base + path, new Blob([body], { type: 'text/plain' }))) {
      return Promise.resolve(null);
    }
    return fetch(base + path, { method: 'POST', credentials: 'same-origin', keepalive: true,
                                headers: { 'Content-Type': 'application/json' }, body: body });
  }

  function seconds() { return Math.round((shown + (since ? Date.now() - since : 0)) / 1000); }
  function left() { if (view) post('_ps/leave', { view: view, seconds: seconds() }, true); }
  function visibility() {
    if (document.visibilityState === 'visible') {
      if (!since) since = Date.now();
    } else {
      if (since) { shown += Date.now() - since; since = null; }
      left();
    }
  }
  function start() {
    if (started) return;
    started = true;
    since = document.visibilityState === 'visible' ? Date.now() : null;
    post('_ps/hit', { path: location.pathname, title: document.title, referrer: document.referrer })
      .then(function (r) { return r && r.status === 200 ? r.json() : null; })
      .then(function (d) { if (d && d.view) view = d.view; })
      .catch(function () {});
    document.addEventListener('visibilitychange', visibility);
    window.addEventListener('pagehide', left);
  }
  function stop() {
    started = false; view = null;
    document.removeEventListener('visibilitychange', visibility);
    window.removeEventListener('pagehide', left);
  }

  function style() {
    if (document.getElementById('ps-consent-style')) return;
    var css = document.createElement('style');
    css.id = 'ps-consent-style';
    css.textContent =
      '.ps-consent{position:fixed;left:1rem;right:1rem;bottom:1rem;z-index:2147483000;max-width:44rem;margin:0 auto;' +
      'padding:1rem 1.15rem;border-radius:var(--ps-radius,10px);background:var(--ps-surface,#fff);color:var(--ps-text,#1d1d1f);' +
      'border:1px solid var(--ps-border,rgba(0,0,0,.15));box-shadow:0 10px 30px rgba(0,0,0,.18);font:inherit;font-size:.95rem;line-height:1.45}' +
      '.ps-consent p{margin:0 0 .8rem}.ps-consent a{color:inherit;text-decoration:underline}' +
      '.ps-consent__actions{display:flex;gap:.6rem;flex-wrap:wrap}' +
      '.ps-consent button{flex:1 1 8rem;padding:.6rem 1rem;border-radius:var(--ps-button-radius,8px);font:inherit;font-weight:600;cursor:pointer;' +
      'border:1px solid var(--ps-accent,#1d1d1f);background:var(--ps-accent,#1d1d1f);color:var(--ps-on-accent,#fff)}' +
      '.ps-consent button:focus-visible{outline:2px solid var(--ps-accent,#1d1d1f);outline-offset:2px}';
    document.head.appendChild(css);
  }
  function close() { if (bar) { bar.remove(); bar = null; } }
  function open() {
    close();
    style();
    bar = document.createElement('div');
    bar.className = 'ps-consent';
    bar.setAttribute('role', 'dialog');
    bar.setAttribute('aria-label', 'Cookies');
    var text = document.createElement('p');
    var more = privacy ? ' <a href="' + privacy.replace(/"/g, '&quot;') + '">How we use it</a>.' : '';
    var actions = document.createElement('div');
    actions.className = 'ps-consent__actions';
    function button(label, fn) {
      var b = document.createElement('button');
      b.type = 'button'; b.textContent = label; b.addEventListener('click', fn);
      actions.appendChild(b);
      return b;
    }
    if (gpc) {
      text.innerHTML = 'Your browser asks sites not to track you, so this site doesn’t record your visit.' + more;
      button('OK', close);
    } else {
      text.innerHTML = 'May we use a cookie to see how people use this site? It records the pages you open, how long ' +
        'you stay and roughly where you are. It’s only used for this site and never shared.' + more;
      button('Accept', function () { remember('yes'); close(); start(); });
      button('Decline', function () {
        var was = answer() === 'yes';
        remember('no'); close(); stop();
        if (was) post('_ps/forget', {}).catch(function () {});
      });
    }
    bar.appendChild(text);
    bar.appendChild(actions);
    document.body.appendChild(bar);
  }

  document.addEventListener('click', function (e) {
    var link = e.target && e.target.closest ? e.target.closest('a[href$="#cookie-settings"]') : null;
    if (link) { e.preventDefault(); open(); }
  });
  window.PSConsent = { open: open };

  function ready() {
    if (gpc) return;
    var a = answer();
    if (a === 'yes') start();
    else if (!a) open();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', ready);
  else ready();
})();
