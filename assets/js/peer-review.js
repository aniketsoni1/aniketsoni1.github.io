/* Peer Review Activities (/profile/, Judging section).
   Progressive enhancement for _includes/profile-peer-review.html: without this
   file every conference row and review record is visible and the controls stay
   hidden. Adds: top-10 view with "Show all", sorting, filters (completion year,
   edition, country), a live status line, and cooperation with the profile
   search (matching rows are revealed even when they are outside the top 10). */
(function () {
  'use strict';
  var dash = document.querySelector('.pr-dash');
  if (!dash) return;
  var table = dash.querySelector('.pr-table');
  var tbody = table && table.tBodies[0];
  if (!tbody) return;

  var TOP = parseInt(table.getAttribute('data-top'), 10) || 10;
  var tools = dash.querySelector('.pr-tools');
  var more = dash.querySelector('.pr-more');
  var reset = dash.querySelector('.pr-reset');
  var status = dash.querySelector('.pr-status');
  var sortBtns = [].slice.call(dash.querySelectorAll('[data-sort]'));
  var selects = [].slice.call(dash.querySelectorAll('select[data-filter]'));
  var state = { sort: 'reviews', done: '', edition: '', country: '', expanded: false };

  // Read each row's numbers once from its data attributes.
  var rows = [].slice.call(tbody.rows).map(function (tr) {
    return {
      tr: tr,
      total: +tr.getAttribute('data-n'),
      latest: +tr.getAttribute('data-latest'),
      cname: tr.getAttribute('data-cname') || '',
      name: tr.getAttribute('data-name') || '',
      out: tr.querySelector('.pr-n'),
      eds: [].slice.call(tr.querySelectorAll('li[data-ed]')).map(function (li) {
        var done = {};
        (li.getAttribute('data-done') || '').split(/\s+/).forEach(function (kv) {
          var p = kv.split(':'); if (p.length === 2) done[p[0]] = +p[1];
        });
        return { li: li, ed: li.getAttribute('data-ed'), geo: li.getAttribute('data-geo'), done: done };
      })
    };
  });

  function filtered() { return !!(state.done || state.edition || state.country); }

  // Reviews in a row that pass the edition, country and completion-year filters
  // (a series can meet in different countries, so country is checked per edition).
  function count(r) {
    var n = 0;
    r.eds.forEach(function (e) {
      var v = 0;
      if ((!state.edition || e.ed === state.edition) && (!state.country || e.geo === state.country)) {
        for (var y in e.done) { if (!state.done || y === state.done) v += e.done[y]; }
      }
      e.li.classList.toggle('is-off', filtered() && v === 0);
      n += v;
    });
    return n;
  }

  function byName(a, b) { return a.name.localeCompare(b.name); }
  var sorters = {
    reviews: function (a, b) { return b.n - a.n || byName(a, b); },
    edition: function (a, b) { return b.latest - a.latest || b.n - a.n || byName(a, b); },
    country: function (a, b) { return a.cname.localeCompare(b.cname) || b.n - a.n || byName(a, b); },
    name: byName
  };

  function plural(n, one, many) { return n + ' ' + (n === 1 ? one : many); }

  function apply() {
    var shown = 0, reviews = 0;
    rows.forEach(function (r) {
      r.n = count(r);
      r.match = r.n > 0;
    });
    rows.slice().sort(sorters[state.sort]).forEach(function (r) {
      tbody.appendChild(r.tr);
      r.tr.classList.toggle('is-out', !r.match);
      r.out.textContent = r.match ? r.n : r.total;
      if (r.match) { shown++; reviews += r.n; }
      r.tr.classList.toggle('is-extra', r.match && shown > TOP);
    });
    var collapse = !filtered() && !state.expanded && shown > TOP;
    table.classList.toggle('is-collapsed', collapse);
    more.hidden = filtered() || shown <= TOP;
    more.textContent = more.getAttribute(state.expanded ? 'data-less' : 'data-more');
    more.setAttribute('aria-expanded', String(state.expanded));
    reset.hidden = !filtered();

    var msg;
    if (filtered()) {
      var bits = [];
      if (state.done) bits.push('completed in ' + state.done);
      if (state.edition) bits.push('for ' + state.edition + ' editions');
      if (state.country) bits.push('for conferences held in ' + dash.querySelector('select[data-filter="country"] option[value="' + state.country + '"]').textContent.replace(/\s*\(\d+\)$/, ''));
      msg = shown ? plural(shown, 'conference series', 'conference series') + ' · ' + plural(reviews, 'review', 'reviews') + ' ' + bits.join(', ')
                  : 'No conference reviews match these filters.';
    } else {
      msg = collapse ? 'Showing the top ' + TOP + ' of ' + rows.length + ' conference series, ranked by completed reviews'
                     : 'Showing all ' + rows.length + ' conference series';
    }
    status.textContent = msg;
  }

  sortBtns.forEach(function (b) {
    b.addEventListener('click', function () {
      state.sort = b.getAttribute('data-sort');
      sortBtns.forEach(function (x) { x.setAttribute('aria-pressed', String(x === b)); });
      apply();
    });
  });
  selects.forEach(function (s) {
    s.addEventListener('change', function () { state[s.getAttribute('data-filter')] = s.value; apply(); });
  });
  reset.addEventListener('click', function () {
    state.done = state.edition = state.country = '';
    selects.forEach(function (s) { s.value = ''; });
    apply();
  });
  more.addEventListener('click', function () {
    state.expanded = !state.expanded;
    apply();
    if (!state.expanded) table.scrollIntoView({ block: 'nearest' });
  });

  // Profile search (inline script in the layout) hides non-matching
  // .pf-searchable rows; the collapse/filter rules are off while it runs.
  // Here: show only the parts of the dashboard that contain a match.
  var q = document.getElementById('pf-q');
  var confs = dash.querySelector('.pr-confs'), open = dash.querySelector('.pr-open'), abs = dash.querySelector('.pr-abstracts');
  function anyVisible(scope) {
    return !!scope && [].some.call(scope.querySelectorAll('.pf-searchable'), function (el) { return el.style.display !== 'none'; });
  }
  function onSearch() {
    var active = !!(q && q.value.trim());
    dash.classList.toggle('is-search', active);
    var c = !active || anyVisible(confs), o = !active || anyVisible(open), a = !active || anyVisible(abs);
    if (confs) confs.setAttribute('data-empty', String(!c));
    if (open) open.setAttribute('data-empty', String(!o));
    if (abs) abs.setAttribute('data-empty', String(!a));
    dash.setAttribute('data-empty', String(active && !c && !o && !a));
    if (!active) apply();
  }
  if (q) q.addEventListener('input', onSearch);

  // Deep link to a conference (#pr-punecon) that is outside the current view.
  function reveal() {
    var id;
    try { id = decodeURIComponent(location.hash.slice(1)); }
    catch (e) { return; }
    var el = id && document.getElementById(id);
    if (!el || !tbody.contains(el)) return;
    if (el.classList.contains('is-out')) {
      state.done = state.edition = state.country = '';
      selects.forEach(function (s) { s.value = ''; });
    }
    state.expanded = true;
    apply();
    el.scrollIntoView({ block: 'start' });
  }
  window.addEventListener('hashchange', reveal);

  tools.hidden = false;
  apply();
  reveal();
})();
