// Each image opens large, with the others a swipe away (GLightbox). Without JavaScript the
// links simply open the image.
if (!window.GLightbox) return;
var group = 'ps-gallery-' + el.id;
el.querySelectorAll('.gallery__link').forEach(function (a) {
  a.classList.add(group);
  var img = a.querySelector('img');
  if (img && img.alt) a.setAttribute('data-description', img.alt);
});
GLightbox({ selector: '.' + group, loop: true, touchNavigation: true, openEffect: ps.reducedMotion ? 'none' : 'zoom' });
