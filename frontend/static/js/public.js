// JavaScript du site public : tout fonctionne aussi sans lui (amélioration progressive).
(function () {
  'use strict';

  // 1. Menu mobile
  var toggle = document.querySelector('.nav-toggle');
  var links = document.getElementById('nav-links');
  if (toggle && links) {
    toggle.addEventListener('click', function () {
      var open = links.classList.toggle('open');
      toggle.setAttribute('aria-expanded', String(open));
      toggle.setAttribute('aria-label', open ? 'Fermer le menu' : 'Ouvrir le menu');
    });
  }

  // 2. Apparition des blocs au défilement
  var reveals = document.querySelectorAll('.reveal');
  if ('IntersectionObserver' in window) {
    var observer = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) {
          entry.target.classList.add('visible');
          observer.unobserve(entry.target);
        }
      });
    }, { threshold: 0.1 });
    reveals.forEach(function (el) { observer.observe(el); });
  } else {
    reveals.forEach(function (el) { el.classList.add('visible'); });
  }

  // 3. Recherche instantanée dans l'annuaire : recharge seulement la zone des résultats.
  var form = document.getElementById('search-form');
  var results = document.getElementById('results');
  if (form && results && window.fetch && window.DOMParser) {
    var timer = null;
    var controller = null;

    var update = function () {
      var params = new URLSearchParams(new FormData(form));
      // Ne garde que les paramètres renseignés dans l'adresse.
      Array.from(params.keys()).forEach(function (key) {
        if (!params.get(key)) params.delete(key);
      });
      var query = params.toString();
      var url = '/usines' + (query ? '?' + query : '');

      if (controller) controller.abort();
      controller = new AbortController();

      fetch(url, { signal: controller.signal })
        .then(function (res) { return res.text(); })
        .then(function (html) {
          var doc = new DOMParser().parseFromString(html, 'text/html');
          var fresh = doc.getElementById('results');
          if (fresh) {
            results.innerHTML = fresh.innerHTML;
            history.replaceState(null, '', url);
          }
        })
        .catch(function (err) {
          if (err.name !== 'AbortError') form.submit(); // repli : rechargement classique
        });
    };

    form.addEventListener('submit', function (e) { e.preventDefault(); update(); });
    form.querySelector('#q').addEventListener('input', function () {
      clearTimeout(timer);
      timer = setTimeout(update, 300);
    });
    form.querySelectorAll('select').forEach(function (select) {
      select.addEventListener('change', update);
    });
  }
})();
