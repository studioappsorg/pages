// Each image opens large, with the others a swipe away (GLightbox). Without JavaScript the
// links simply open the image.
if (!window.GLightbox) return;
var group = 'ps-gallery-' + el.id;
el.querySelectorAll('.gallery__link').forEach(function (a) {
  a.classList.add(group);
  var img = a.querySelector('img');
  if (img && img.alt) a.setAttribute('data-description', img.alt);
});
var box = GLightbox({ selector: '.' + group, loop: true, touchNavigation: true, openEffect: ps.reducedMotion ? 'none' : 'zoom' });

// An image with a dark version opens in the version on show.
var pairs = [].slice.call(el.querySelectorAll('.gallery__link')).map(function (a) {
  var dark = a.querySelector('.ps-only-dark');
  return dark && { link: a, light: a.getAttribute('href'), dark: dark.getAttribute('src') };
}).filter(Boolean);
function follow() {
  pairs.forEach(function (p) { p.link.setAttribute('href', ps.dark() ? p.dark : p.light); });
  box.reload();
}
if (pairs.length) {
  if (ps.dark()) follow();
  new MutationObserver(follow).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
  matchMedia('(prefers-color-scheme: dark)').addEventListener('change', follow);
}
