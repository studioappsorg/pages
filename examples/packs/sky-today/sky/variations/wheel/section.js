// Fetch the positions from the site's ephemeris connection (the key stays on the server) and draw
// them: a wheel of the signs, and the same as a list (which screen readers read).
var box = el.querySelector('.sky__inner');
var note = el.querySelector('.sky__note');
var wheel = el.querySelector('.sky__wheel');
var list = el.querySelector('.sky__list');
var ns = 'http://www.w3.org/2000/svg';
var signs = ['♈', '♉', '♊', '♋', '♌', '♍', '♎', '♏', '♐', '♑', '♒', '♓'];
var date = box.getAttribute('data-date') || new Date().toISOString().slice(0, 10);
note.textContent = 'Finding the Sun, Moon and planets…';

function add(parent, name, attrs, text) {
  var node = document.createElementNS(ns, name);
  Object.keys(attrs).forEach(function (k) { node.setAttribute(k, attrs[k]); });
  if (text) node.textContent = text;
  parent.appendChild(node);
  return node;
}
var svg = add(wheel, 'svg', { viewBox: '-120 -120 240 240', role: 'img',
  'aria-label': 'The signs, with the Sun, Moon and planets (listed beside it)' });

function at(longitude, radius) {  // 0° Aries on the left, the signs running anticlockwise
  var a = (180 - longitude) * Math.PI / 180;
  return { x: radius * Math.cos(a), y: -radius * Math.sin(a) };
}

ps.api(box.getAttribute('data-connection') || 'ephemeris', '/v1/positions', { date: date }).then(function (data) {
  note.hidden = true;
  el.querySelector('.sky__when').textContent = 'On ' + data.date + (data.approximate ? ' (approximate positions)' : '');
  add(svg, 'circle', { class: 'ring', r: 112 });
  add(svg, 'circle', { class: 'ring', r: 90 });
  add(svg, 'circle', { class: 'ring', r: 40 });
  for (var s = 0; s < 12; s++) {
    var a = at(s * 30, 90), b = at(s * 30, 112), c = at(s * 30 + 15, 101);
    add(svg, 'line', { class: 'spoke', x1: a.x, y1: a.y, x2: b.x, y2: b.y });
    add(svg, 'text', { class: 'sign', x: c.x, y: c.y, 'font-size': 10 }, signs[s]);
  }
  var placed = [];
  data.bodies.forEach(function (body) {
    var radius = 74;
    placed.forEach(function (other) {  // step inwards when bodies are close together
      if (Math.abs(((body.longitude - other.longitude + 540) % 360) - 180) < 8 && other.radius === radius) radius -= 15;
    });
    placed.push({ longitude: body.longitude, radius: radius });
    var t1 = at(body.longitude, 86), t2 = at(body.longitude, 90), p = at(body.longitude, radius);
    add(svg, 'line', { class: 'tick', x1: t1.x, y1: t1.y, x2: t2.x, y2: t2.y });
    var g = add(svg, 'g', { class: 'body' });
    add(g, 'circle', { cx: p.x, cy: p.y, r: 7 });
    add(g, 'text', { x: p.x, y: p.y, 'font-size': 9 }, body.glyph);
    var li = document.createElement('li');
    li.innerHTML = '<span class="sky__glyph" aria-hidden="true"></span><span class="sky__name"></span><span class="sky__where"></span>';
    li.children[0].textContent = body.glyph;
    li.children[1].textContent = body.name;
    li.children[2].textContent = body.degree + '° ' + body.sign + (body.retrograde ? ' (retrograde)' : '');
    list.appendChild(li);
  });
}).catch(function (error) {
  note.textContent = "The sky couldn't be fetched: " + error.message;
});
