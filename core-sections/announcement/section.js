// Shows the bar between its dates, and remembers when a visitor closes it (until the message
// changes). In the editor's preview it's always there, so it can be edited.
var bar = el.querySelector('.ann');
if (!bar || bar.getAttribute('data-preview') === 'true') return;
var now = new Date();
var today = [now.getFullYear(), ('0' + (now.getMonth() + 1)).slice(-2), ('0' + now.getDate()).slice(-2)].join('-');
var from = bar.getAttribute('data-from'), until = bar.getAttribute('data-until');
var message = bar.querySelector('.ann__text').textContent.trim();
var closed = '';
try { closed = localStorage.getItem('ps-announcement') || ''; } catch (e) {}
bar.hidden = (from && today < from) || (until && today > until) || closed === message;
bar.setAttribute('data-ready', '');
var button = bar.querySelector('.ann__close');
if (button) {
  button.hidden = false;
  button.addEventListener('click', function () {
    bar.hidden = true;
    try { localStorage.setItem('ps-announcement', message); } catch (e) {}
  });
}
