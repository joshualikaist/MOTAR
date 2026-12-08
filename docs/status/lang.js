// EN | 한국어 switch. Loaded in <head> so the stored choice applies before the first paint.
(function (root) {
  var KEY = 'motar-lang';
  var doc = root.document, html = doc.documentElement;

  function read() {
    try { return root.localStorage.getItem(KEY); } catch (e) { return null; }
  }

  function apply(lang, save) {
    html.setAttribute('data-lang', lang);
    html.setAttribute('lang', lang);
    if (save) {
      try { root.localStorage.setItem(KEY, lang); } catch (e) { /* storage blocked: choice lasts this page only */ }
    }
    var buttons = doc.querySelectorAll('[data-lang-set]');
    for (var i = 0; i < buttons.length; i++) {
      buttons[i].setAttribute('aria-pressed', String(buttons[i].getAttribute('data-lang-set') === lang));
    }
  }

  var first = read();
  if (first !== 'en' && first !== 'ko') {
    first = /^ko\b/i.test(root.navigator && root.navigator.language || '') ? 'ko' : 'en';
  }
  html.className += (html.className ? ' ' : '') + 'js';
  apply(first, false);

  doc.addEventListener('DOMContentLoaded', function () {
    apply(html.getAttribute('data-lang'), false);
    doc.addEventListener('click', function (event) {
      var node = event.target;
      while (node && node !== doc && !(node.getAttribute && node.getAttribute('data-lang-set'))) node = node.parentNode;
      if (node && node !== doc) apply(node.getAttribute('data-lang-set'), true);
    });
  });
})(this);
