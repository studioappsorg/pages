// The map loads when it's asked for, so nothing goes to Google before that. The address goes into
// its links safely whatever is in it (a # or an & would otherwise cut it short).
var directions = el.querySelector('.loc__directions');
if (directions) {
  var place = directions.closest('div').querySelector('p').textContent.trim();
  directions.href = 'https://www.google.com/maps/dir/?api=1&destination=' + encodeURIComponent(place);
}
var phone = el.querySelector('.loc__phone');
if (phone) phone.href = 'tel:' + phone.textContent.replace(/[^0-9+*#]/g, '');
var map = el.querySelector('.loc__map');
var show = el.querySelector('.loc__show');
if (!map || !show) return;
show.hidden = !map.getAttribute('data-address');
show.addEventListener('click', function () {
  var address = map.getAttribute('data-address');
  var frame = document.createElement('iframe');
  frame.className = 'loc__frame';
  frame.title = 'Map: ' + address;
  frame.src = 'https://www.google.com/maps?output=embed&q=' + encodeURIComponent(address);
  frame.allowFullscreen = true;
  map.replaceChildren(frame);
  frame.focus();
});
