/* One controller owns timeline category, search and year state. Native details
   remain the no-script fallback; screen-only filtering never removes print data. */
(function () {
  'use strict';
  var tl = document.getElementById('timeline');
  if (!tl) return;
  var years = Array.from(tl.querySelectorAll('details.pf-tl-year, details.pf-tl-forth'));
  var rows = Array.from(tl.querySelectorAll('.pf-tl-list li'));
  var filter = tl.querySelector('.pf-tl-filter');
  var live = tl.querySelector('.pf-tl-live');
  var category = 'all', query = '', searchSaved = null, categorySaved = null;
  tl.querySelector('.pf-tl-controls').hidden = false;
  filter.hidden = false;
  function opened() { return years.map(function (d) { return d.open; }); }
  function restore(s) { years.forEach(function (d, i) { d.open = s[i]; }); }
  function say(t) { live.textContent = t; }
  function render(expand) {
    var hits = 0;
    rows.forEach(function (li) {
      var hit = (category === 'all' || li.dataset.g === category) && (!query || li.textContent.toLowerCase().indexOf(query) !== -1);
      li.classList.toggle('tl-miss', !hit);
      if (hit) hits++;
    });
    years.forEach(function (d) {
      var any = !!d.querySelector('li:not(.tl-miss)');
      d.classList.toggle('tl-nomatch', !any);
      if (expand) d.open = any;
    });
    tl.style.display = query && !hits ? 'none' : '';
    filter.querySelectorAll('button').forEach(function (b) {
      var on = b.dataset.g === category;
      b.classList.toggle('is-on', on); b.setAttribute('aria-pressed', String(on));
    });
    tl.querySelectorAll('.pf-seg').forEach(function (s) { s.style.opacity = category === 'all' || s.dataset.g === category ? '' : '0.15'; });
    return hits;
  }
  function setCategory(g) {
    if (!filter.querySelector('[data-g="' + g + '"]')) return;
    if (category === 'all' && g !== 'all') categorySaved = opened();
    category = g; render(g !== 'all');
    if (g === 'all' && categorySaved) { restore(categorySaved); categorySaved = null; }
    say(g === 'all' ? 'All timeline categories shown' : 'Timeline category selected');
  }
  filter.addEventListener('click', function (e) { var b = e.target.closest('button'); if (b) setCategory(b.dataset.g); });
  window.addEventListener('profile:timeline-filter', function (e) { setCategory(e.detail.category); });
  window.addEventListener('profile:search', function (e) {
    var t = e.detail.query;
    if (t && !query) { searchSaved = { open: opened(), category: category, categorySaved: categorySaved }; category = 'all'; }
    query = t;
    var hits = render(!!query);
    e.detail.timelineMatches = query ? hits : 0;
    if (!query && searchSaved) {
      category = searchSaved.category; categorySaved = searchSaved.categorySaved;
      render(false); restore(searchSaved.open); searchSaved = null;
    }
    say(query ? hits + ' timeline milestones match' : '');
  });
  tl.addEventListener('click', function (e) {
    var b = e.target.closest('[data-tl]'); if (!b) return;
    var open = b.dataset.tl === 'expand';
    years.forEach(function (d) { if (!d.classList.contains('tl-nomatch')) d.open = open; });
    say(open ? 'All visible years expanded' : 'All years collapsed');
  });
  function openTarget() {
    var id; try { id = decodeURIComponent(location.hash.slice(1)); } catch (e) { return; }
    if (!/^tl-/.test(id)) return;
    var el = document.getElementById(id); if (!el) return;
    var d = el.matches('details') ? el : el.closest('details'); if (!d) return;
    if (d.classList.contains('tl-nomatch') || el.classList.contains('tl-miss')) setCategory('all');
    d.open = true;
    requestAnimationFrame(function () {
      var focus = el.matches('details') ? el.querySelector('summary') : el.querySelector('a');
      el.scrollIntoView({ block: el.matches('details') ? 'start' : 'center', behavior: 'instant' });
      if (focus) focus.focus({ preventScroll: true });
    });
  }
  window.addEventListener('hashchange', openTarget);
  openTarget();
})();
