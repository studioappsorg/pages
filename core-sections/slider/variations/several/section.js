// A slider with arrows and dots (Swiper). Without JavaScript the slides are a row to scroll.
if (!window.Swiper) return;
var controls = el.querySelector('.slider__controls');
var several = el.classList.contains('ps-v-several');
var view = Number(el.querySelector('.swiper').getAttribute('data-view')) || 3;
controls.hidden = false;
new Swiper(el.querySelector('.swiper'), {
  slidesPerView: 1,
  spaceBetween: 16,
  speed: ps.reducedMotion ? 0 : 400,
  keyboard: { enabled: true, onlyInViewport: true },
  a11y: { enabled: true, prevSlideMessage: 'Previous', nextSlideMessage: 'Next' },
  navigation: { prevEl: el.querySelector('.slider__prev'), nextEl: el.querySelector('.slider__next') },
  pagination: { el: el.querySelector('.slider__dots'), clickable: true },
  breakpoints: several ? { 720: { slidesPerView: view > 4 ? 3 : 2, spaceBetween: 20 }, 1040: { slidesPerView: view, spaceBetween: 24 } } : {}
});
