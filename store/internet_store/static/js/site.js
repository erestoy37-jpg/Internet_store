(function () {
  'use strict';

  /* ---------- Каталог: випадаюче меню в шапці ---------- */
  var cbtn = document.getElementById('catalog-btn');
  var cpanel = document.getElementById('catalog-panel');
  if (cbtn && cpanel) {
    function setCatalog(open) {
      cpanel.hidden = !open;
      cbtn.setAttribute('aria-expanded', open ? 'true' : 'false');
    }
    cbtn.addEventListener('click', function (e) { e.stopPropagation(); setCatalog(cpanel.hidden); });
    document.addEventListener('click', function (e) {
      if (!cpanel.hidden && !cpanel.contains(e.target)) setCatalog(false);
    });
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape') setCatalog(false); });
  }

  /* ---------- Категорії на телефоні (нижня панель) ---------- */
  var sheet = document.getElementById('sheet');
  if (sheet) {
    document.querySelectorAll('[data-sheet-open]').forEach(function (b) {
      b.addEventListener('click', function () { sheet.hidden = false; document.body.classList.add('no-scroll'); });
    });
    function closeSheet() { sheet.hidden = true; document.body.classList.remove('no-scroll'); }
    sheet.addEventListener('click', function (e) { if (e.target === sheet) closeSheet(); });
    sheet.querySelector('[data-sheet-close]').addEventListener('click', closeSheet);
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape') closeSheet(); });
  }

  /* ---------- Панель кошика ---------- */
  var drawer = document.getElementById('cart-drawer');
  var scrim = document.getElementById('scrim');
  if (drawer && scrim && location.pathname !== '/cart/') {
    function openCart() {
      drawer.classList.add('open');
      scrim.classList.add('open');
      drawer.setAttribute('aria-hidden', 'false');
      document.body.classList.add('no-scroll');
    }
    function closeCart() {
      drawer.classList.remove('open');
      scrim.classList.remove('open');
      drawer.setAttribute('aria-hidden', 'true');
      document.body.classList.remove('no-scroll');
    }
    document.querySelectorAll('[data-cart-open]').forEach(function (a) {
      a.addEventListener('click', function (e) { e.preventDefault(); openCart(); });
    });
    scrim.addEventListener('click', closeCart);
    drawer.querySelector('.d-close').addEventListener('click', closeCart);
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape') closeCart(); });

    // після «В кошик» / «Оновити» / «Видалити» адреса містить #cart - відкриваємо панель
    if (location.hash === '#cart') {
      openCart();
      history.replaceState(null, '', location.pathname + location.search);
    }
  }

  /* ---------- Перемикач теми ---------- */
  var root = document.documentElement;
  var tbtn = document.getElementById('theme-toggle');
  if (tbtn) {
    var mq = window.matchMedia('(prefers-color-scheme: dark)');
    var current = function () { return root.getAttribute('data-theme') || (mq.matches ? 'dark' : 'light'); };
    var sync = function () { tbtn.setAttribute('aria-pressed', current() === 'dark' ? 'true' : 'false'); };
    tbtn.addEventListener('click', function () {
      var next = current() === 'dark' ? 'light' : 'dark';
      root.setAttribute('data-theme', next);
      try { localStorage.setItem('theme', next); } catch (e) {}
      sync();
    });
    mq.addEventListener('change', sync);
    sync();
  }

  /* ---------- Слайдер на головній ---------- */
  document.querySelectorAll('[data-slider]').forEach(function (box) {
    var slides = box.querySelectorAll('.hs-slide');
    var dots = box.querySelectorAll('.hs-dot');
    if (slides.length < 2) return;
    var i = 0, timer = null;
    var reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    function show(n) {
      i = (n + slides.length) % slides.length;
      slides.forEach(function (s, k) { s.classList.toggle('active', k === i); });
      dots.forEach(function (d, k) { d.classList.toggle('active', k === i); });
    }
    function start() { if (!reduce) { stop(); timer = setInterval(function () { show(i + 1); }, 6000); } }
    function stop() { if (timer) { clearInterval(timer); timer = null; } }

    box.querySelector('.prev').addEventListener('click', function () { show(i - 1); start(); });
    box.querySelector('.next').addEventListener('click', function () { show(i + 1); start(); });
    dots.forEach(function (d, k) { d.addEventListener('click', function () { show(k); start(); }); });
    box.addEventListener('mouseenter', stop);
    box.addEventListener('mouseleave', start);
    box.addEventListener('focusin', stop);
    box.addEventListener('focusout', start);

    var x0 = null;
    box.addEventListener('touchstart', function (e) { x0 = e.touches[0].clientX; }, { passive: true });
    box.addEventListener('touchend', function (e) {
      if (x0 === null) return;
      var dx = e.changedTouches[0].clientX - x0;
      if (Math.abs(dx) > 40) { show(dx < 0 ? i + 1 : i - 1); start(); }
      x0 = null;
    });
    start();
  });
})();