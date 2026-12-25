// Small pictures bring their large one into view.
var strip = el.querySelector('[data-strip]'), thumbs = el.querySelector('[data-thumbs]');
if (strip && thumbs) {
  var buttons = [].slice.call(thumbs.children);
  // As tall as the picture showing, so a wide one isn't left in a tall one's space.
  var fit = function (at) { var img = strip.children[at] && strip.children[at].querySelector('img:not([hidden])'); if (img && img.offsetHeight) strip.style.height = strip.children[at].firstElementChild.offsetHeight + 'px'; };
  var mark = function () {
    var at = Math.round(strip.scrollLeft / Math.max(1, strip.clientWidth));
    fit(at);
    buttons.forEach(function (b, i) { if (i === at) b.setAttribute('aria-current', 'true'); else b.removeAttribute('aria-current'); });
  };
  thumbs.hidden = false;
  buttons.forEach(function (b, i) { b.addEventListener('click', function () { strip.scrollTo({ left: i * strip.clientWidth, behavior: ps.reducedMotion ? 'auto' : 'smooth' }); }); });
  strip.addEventListener('scroll', mark, { passive: true });
  addEventListener('resize', mark);
  addEventListener('load', mark);
  mark();
}
// The first part of the information starts open.
var first = el.querySelector('[data-info] details');
if (first) first.open = true;
// The information as tabs. Without this, each opens on its own.
var info = el.querySelector('[data-info="Tabs"]');
var parts = info ? [].slice.call(info.querySelectorAll('details')) : [];
if (parts.length > 1) {
  var bar = document.createElement('div');
  bar.className = 'pr__tabs';
  bar.setAttribute('role', 'tablist');
  var tabs = parts.map(function (part, i) {
    var b = document.createElement('button');
    b.type = 'button';
    b.setAttribute('role', 'tab');
    b.textContent = part.querySelector('summary').textContent;
    b.addEventListener('click', function () { pick(i); });
    b.addEventListener('keydown', function (e) {
      var by = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0;
      if (by) { e.preventDefault(); var n = (i + by + tabs.length) % tabs.length; pick(n); tabs[n].focus(); }
    });
    part.setAttribute('role', 'tabpanel');
    part.setAttribute('aria-label', b.textContent);
    bar.appendChild(b);
    return b;
  });
  var pick = function (n) {
    parts.forEach(function (p, i) { p.open = i === n; });
    tabs.forEach(function (t, i) { t.setAttribute('aria-selected', String(i === n)); t.tabIndex = i === n ? 0 : -1; });
  };
  info.insertBefore(bar, info.firstChild);
  info.classList.add('is-tabs');
  pick(0);
}
