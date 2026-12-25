// A YouTube or Vimeo video loads when it's played, so nothing goes to them before that. Without
// JavaScript, or for an address from anywhere else, the link opens the video where it lives.
var link = el.querySelector('.vid__play');
if (!link) return;
function player(address) {
  var url;
  try { url = new URL(address); } catch (e) { return ''; }
  var host = url.hostname.replace(/^(www|m)\./, ''), parts = url.pathname.split('/').filter(Boolean), id = '';
  if (host === 'youtu.be') id = parts[0];
  else if (host === 'youtube.com' || host === 'youtube-nocookie.com') id = parts[0] === 'watch' ? url.searchParams.get('v') : /^(embed|shorts|live)$/.test(parts[0]) ? parts[1] : '';
  if (id && /^[\w-]{6,20}$/.test(id)) {
    var start = parseInt(url.searchParams.get('t') || url.searchParams.get('start'), 10);
    return 'https://www.youtube-nocookie.com/embed/' + id + '?autoplay=1&rel=0' + (start > 0 ? '&start=' + start : '');
  }
  if (host === 'vimeo.com' || host === 'player.vimeo.com') {
    var at = parts.findIndex(function (p) { return /^\d+$/.test(p); });
    if (at < 0) return '';
    var hash = url.searchParams.get('h') || (/^[0-9a-f]{6,}$/.test(parts[at + 1] || '') ? parts[at + 1] : '');
    return 'https://player.vimeo.com/video/' + parts[at] + '?autoplay=1&dnt=1' + (hash ? '&h=' + hash : '');
  }
  return '';
}
link.addEventListener('click', function (e) {
  var src = player(link.href);
  if (!src || e.ctrlKey || e.metaKey || e.shiftKey) return;
  e.preventDefault();
  var frame = document.createElement('iframe');
  frame.title = link.getAttribute('data-title') || 'Video';
  frame.allow = 'autoplay; fullscreen; picture-in-picture; encrypted-media';
  frame.allowFullscreen = true;
  frame.referrerPolicy = 'strict-origin-when-cross-origin';
  frame.src = src;
  link.replaceWith(frame);
  frame.focus();
});
