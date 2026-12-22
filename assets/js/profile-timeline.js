/* Career timeline year controls (Phase 8B). The years are native <details>
   elements, so they open, close and print without JavaScript. This adds Expand
   all / Collapse all, opens the right year for a deep link or a profile search,
   and restores the reader's own open/closed state when the search is cleared.
   Printing is handled by the profile's print handler, which opens every
   <details> and restores them afterwards. */
(function () {
  'use strict';
  var tl = document.getElementById('timeline');
  if (!tl) return;
  var years = Array.prototype.slice.call(tl.querySelectorAll('details.pf-tl-year, details.pf-tl-forth'));
  var controls = tl.querySelector('.pf-tl-controls');
  var live = tl.querySelector('.pf-tl-live');
  var q = document.getElementById('pf-q');
  var searchSaved = null;
  if (controls) controls.hidden = false;

  function say(t) { if (live) { live.textContent = ''; setTimeout(function () { live.textContent = t; }, 30); } }
  tl.addEventListener('click', function (e) {
    var b = e.target.closest('[data-tl]'); if (!b) return;
    var open = b.getAttribute('data-tl') === 'expand';
    years.forEach(function (d) { if (d.style.display !== 'none') d.open = open; });
    say(open ? 'All years expanded' : 'All years collapsed');
  });

  // Deep links: #tl-YYYY, #tl-forthcoming or an event id (#tl-ev-...).
  function openTarget() {
    var id = decodeURIComponent((location.hash || '').slice(1));
    if (!/^tl-/.test(id)) return;
    var el = document.getElementById(id); if (!el) return;
    var d = el.tagName === 'DETAILS' ? el : el.closest('details.pf-tl-year, details.pf-tl-forth');
    if (d) d.open = true;
    if (el.tagName !== 'DETAILS') {
      var a = el.querySelector('a');
      requestAnimationFrame(function () { el.scrollIntoView({ block: 'center' }); if (a) a.focus({ preventScroll: true }); });
    }
  }
  window.addEventListener('hashchange', openTarget);
  openTarget();

  // Profile search also searches the timeline: matching years open, other rows hide.
  if (q) q.addEventListener('input', function () {
    var t = q.value.trim().toLowerCase();
    if (t && !searchSaved) searchSaved = years.map(function (d) { return d.open; });
    var hits = 0;
    years.forEach(function (d) {
      var any = false;
      d.querySelectorAll('.pf-tl-list li').forEach(function (li) {
        var hit = !t || li.textContent.toLowerCase().indexOf(t) !== -1;
        li.classList.toggle('tl-miss', !hit); if (hit && t) { any = true; hits++; }
      });
      if (t) { d.open = any; d.classList.toggle('tl-nomatch', !any); } else d.classList.remove('tl-nomatch');
    });
    if (!t && searchSaved) { years.forEach(function (d, i) { d.open = searchSaved[i]; }); searchSaved = null; }
    if (t) say(hits ? hits + ' timeline milestone' + (hits === 1 ? '' : 's') + ' match' : 'No timeline milestones match');
  });
})();
