/* Native disclosure button, keyboard support, and a visible no-script fallback. */
(function () {
  var button = document.getElementById('nav-toggle');
  var menu = document.getElementById('primary-navigation');
  if (!button || !menu) return;
  var mobile = window.matchMedia('(max-width: 1100px)');
  var previousOverflow = '';
  var isOpen = false;
  var background = [];

  function close(restoreFocus) {
    if (isOpen) document.body.style.overflow = previousOverflow;
    background.forEach(function (x) { x[0].inert = x[1]; });
    background = [];
    isOpen = false;
    document.body.classList.remove('nav-open');
    menu.classList.remove('is-open');
    button.setAttribute('aria-expanded', 'false');
    button.setAttribute('aria-label', 'Open navigation menu');
    if (restoreFocus) button.focus();
  }
  function open() {
    if (!mobile.matches) return;
    previousOverflow = document.body.style.overflow;
    isOpen = true;
    document.body.classList.add('nav-open');
    background = Array.prototype.filter.call(document.body.children, function (el) { return el !== nav && !el.matches('script, style, link'); })
      .map(function (el) { var state = [el, el.inert]; el.inert = true; return state; });
    document.body.style.overflow = 'hidden';
    menu.classList.add('is-open');
    button.setAttribute('aria-expanded', 'true');
    button.setAttribute('aria-label', 'Close navigation menu');
    var first = menu.querySelector('a');
    if (first) first.focus();
  }
  button.hidden = false;
  document.documentElement.classList.add('nav-enhanced');
  var nav = document.getElementById('nav');
  function measure() { document.documentElement.style.setProperty('--nav-height', nav.offsetHeight + 'px'); }
  measure();
  if (window.ResizeObserver) new ResizeObserver(measure).observe(nav);
  else window.addEventListener('resize', measure);
  button.addEventListener('click', function () { if (isOpen) close(true); else open(); });
  menu.addEventListener('click', function (e) { if (e.target.closest('a')) close(false); });
  document.addEventListener('keydown', function (e) {
    if (!isOpen) return;
    if (e.key === 'Escape') { e.preventDefault(); close(true); return; }
    if (e.key !== 'Tab') return;
    var links = Array.prototype.slice.call(menu.querySelectorAll('a[href]'));
    var focusable = [button].concat(links);
    var current = focusable.indexOf(document.activeElement);
    var next = current + (e.shiftKey ? -1 : 1);
    if (current === -1 || next < 0 || next >= focusable.length) {
      e.preventDefault();
      focusable[e.shiftKey ? focusable.length - 1 : 0].focus();
    }
  });
  mobile.addEventListener('change', function () { close(false); });
})();
