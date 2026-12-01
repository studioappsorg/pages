// Opening a question closes the others (the browser's own exclusive <details>).
el.querySelectorAll('details').forEach(function (d) { d.setAttribute('name', 'faq-' + el.id); });
