/* Global Professional & Research Connections (Phase 8B).
   Progressive enhancement over the server-rendered table in #map: the table and
   the worldwide list stay complete without JavaScript and in print. With JavaScript
   this adds the world map (local SVG, loaded when the section approaches the
   viewport), participation and activity filters shared by map and table, country
   panels, zoom and pan, and an expanded view. Marker shape carries the meaning:
   filled circle = in person, ring = remote, square = geographic association only. */
(function () {
  'use strict';
  var sec = document.getElementById('map');
  var dataEl = document.getElementById('pf-map-data');
  if (!sec || !dataEl) return;
  var D; try { D = JSON.parse(dataEl.textContent); } catch (e) { return; }
  var NS = 'http://www.w3.org/2000/svg';
  var reduce = window.matchMedia('(prefers-reduced-motion: reduce)');
  var wrap = sec.querySelector('.pm-mapwrap'), mapEl = sec.querySelector('.pm-map'), canvas = sec.querySelector('.pm-canvas');
  var ctl = sec.querySelector('.pm-controls'), tip = sec.querySelector('.pm-tip'), panel = sec.querySelector('.pm-panel');
  var countOut = sec.querySelector('.pm-count'), empty = sec.querySelector('.pm-empty');
  var rows = Array.prototype.slice.call(sec.querySelectorAll('.pm-table tbody tr'));
  var wwItems = Array.prototype.slice.call(sec.querySelectorAll('.pm-ww li'));
  var gLabel = {}; D.groups.forEach(function (g) { gLabel[g.k] = g.l; });
  var mLabel = { online: 'Worldwide / online' }; D.modes.forEach(function (m) { mLabel[m.k] = m.l; });
  var ORDER = ['in_person', 'remote', 'location'];
  var SHORT = { in_person: 'in person', remote: 'remote', location: 'association only' };
  var VB0 = (mapEl.getAttribute('data-vb') || '0 0 960 427').split(' ').map(Number);
  var vb = VB0.slice(), svg = null, mkLayer = null, lastFocus = null, selC = null;
  var widget = sec.querySelector('.pm-widget'), dialog = sec.querySelector('.pm-expanded');
  var countryMenu = sec.querySelector('#pm-country'), home = document.createComment('map home');
  widget.before(home);
  var loading = false, panning = false, fullReturn = null;
  var state = { mode: 'all', k: 'all', view: 'map' };
  try { var saved = JSON.parse(sessionStorage.getItem('pm-state') || 'null'); if (saved) {
    if (['all'].concat(ORDER).indexOf(saved.mode) !== -1) state.mode = saved.mode;
    if (saved.k === 'all' || D.groups.some(function (g) { return g.k === saved.k; })) state.k = saved.k;
    if (saved.view === 'map' || saved.view === 'table') state.view = saved.view;
  } } catch (e) {}

  function esc(t) { return String(t).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  function match(it) { return (state.mode === 'all' || it.m === state.mode) && (state.k === 'all' || it.k === state.k); }
  function visible() { return D.items.filter(match); }
  function save() { try { sessionStorage.setItem('pm-state', JSON.stringify(state)); } catch (e) {} }

  // ── Statistics, table and worldwide list follow the filters ──
  function update(temporary) {
    hideTip();
    var vis = visible(), cs = {}, n = { in_person: 0, remote: 0, location: 0, online: 0 };
    vis.forEach(function (it) { n[it.m]++; if (it.c !== 'WW') cs[it.c] = 1; });
    var cn = Object.keys(cs).length;
    var set = function (k, v) { var el = sec.querySelector('[data-stat="' + k + '"]'); if (el) el.textContent = v; };
    set('countries', cn); set('in_person', n.in_person); set('remote', n.remote); set('location', n.location); set('online', n.online);
    var ids = {}; vis.forEach(function (it) { ids['pm-' + it.id] = 1; });
    rows.forEach(function (tr) { tr.hidden = !ids[tr.id]; });
    wwItems.forEach(function (li) { li.hidden = !(state.mode === 'all' && (state.k === 'all' || li.getAttribute('data-k') === state.k)); });
    countOut.innerHTML = vis.length ? 'Showing <b>' + vis.length + '</b> record' + (vis.length === 1 ? '' : 's') + ' in <b>' + cn + '</b> associated countr' + (cn === 1 ? 'y' : 'ies') +
      (n.online ? ' and <b>' + n.online + '</b> worldwide or online' : '') : 'No records match these filters.';
    empty.hidden = vis.length > 0;
    ctl.querySelectorAll('[data-mode]').forEach(function (b) { var on = b.getAttribute('data-mode') === state.mode; b.classList.toggle('is-on', on); b.setAttribute('aria-pressed', String(on)); });
    ctl.querySelectorAll('[data-k]').forEach(function (b) { var on = b.getAttribute('data-k') === state.k; b.classList.toggle('is-on', on); b.setAttribute('aria-pressed', String(on)); });
    ctl.querySelectorAll('[data-view]').forEach(function (b) { var on = b.getAttribute('data-view') === state.view; b.classList.toggle('is-on', on); b.setAttribute('aria-pressed', String(on)); });
    sec.classList.toggle('pm-view-table', state.view === 'table');
    drawMarkers(vis);
    if (selC && !vis.some(function (it) { return it.c === selC; })) closePanel(false);
    else if (selC) openPanel(selC, false);
    countryMenu.innerHTML = '<option value="">Choose a country</option>' + Object.keys(cs).sort(function (a, b) { return D.geo[a][0].localeCompare(D.geo[b][0]); }).map(function (c) { return '<option value="' + c + '">' + esc(D.geo[c][0]) + '</option>'; }).join('');
    countryMenu.value = selC || ''; countryMenu.disabled = !cn;
    if (!temporary) save();
  }

  // ── Map ──
  function byCountry(vis) {
    var out = {};
    vis.forEach(function (it) { if (it.c === 'WW' || !D.geo[it.c]) return; (out[it.c] = out[it.c] || []).push(it); });
    return out;
  }
  function summary(c, list) {
    var n = { in_person: 0, remote: 0, location: 0 }, cats = {}, ys = {};
    list.forEach(function (it) { n[it.m]++; cats[gLabel[it.k]] = 1; String(it.y).split(/,\s*/).forEach(function (y) { if (y) ys[y] = 1; }); });
    var yl = Object.keys(ys).sort();
    return { n: n, cats: Object.keys(cats), years: yl.length ? (yl.length > 1 ? yl[0] + ' - ' + yl[yl.length - 1] : yl[0]) : '' };
  }
  function breakdown(n) { return ORDER.filter(function (m) { return n[m]; }).map(function (m) { return n[m] + ' ' + SHORT[m]; }).join(', '); }
  function shape(m, x) {
    var el = document.createElementNS(NS, m === 'location' ? 'rect' : 'circle');
    if (m === 'location') { el.setAttribute('x', x - 5.5); el.setAttribute('y', -10); el.setAttribute('width', 11); el.setAttribute('height', 11); }
    else { el.setAttribute('cx', x); el.setAttribute('cy', -4.5); el.setAttribute('r', 5.5); }
    el.setAttribute('class', m === 'location' ? 'pm-s-lo' : m === 'remote' ? 'pm-s-rm' : 'pm-s-in');
    return el;
  }
  function drawMarkers(vis) {
    if (!svg || !svg.getBoundingClientRect().width) return;
    var started = performance.now(), bc = byCountry(vis), placed = [];
    var scale = 1 / svg.getScreenCTM().a; // marker dimensions are CSS pixels, at every zoom
    var present = {};
    svg.querySelectorAll('.pm-land path').forEach(function (p) { p.classList.toggle('has', !!bc[p.dataset.c]); p.classList.toggle('sel', p.dataset.c === selC); });
    Object.keys(bc).sort().forEach(function (c) {
      var g = D.geo[c], list = bc[c], info = summary(c, list);
      if (g[1] < vb[0] || g[1] > vb[0] + vb[2] || g[2] < vb[1] || g[2] > vb[1] + vb[3]) return;
      present[c] = true;
      var modes = ORDER.filter(function (m) { return info.n[m]; });
      var width = Math.max(32, modes.length * 16 + 10), height = 36;
      var pos = null;
      // Resolve nearby country badges in screen space. A leader keeps their true
      // geographic anchors explicit; boundaries and country coordinates never move.
      for (var radius = 0; radius <= 160 && !pos; radius += 12) {
        for (var a = 0; a < (radius ? 16 : 1); a++) {
          var x = g[1] + Math.cos(a * Math.PI / 8) * radius * scale;
          var y = g[2] + Math.sin(a * Math.PI / 8) * radius * scale;
          x = Math.max(vb[0] + width * scale / 2 + 2 * scale, Math.min(x, vb[0] + vb[2] - width * scale / 2 - 2 * scale));
          y = Math.max(vb[1] + 20 * scale, Math.min(y, vb[1] + vb[3] - 20 * scale));
          if (!placed.some(function (p) { return Math.abs(p.x - x) < (p.w + width) * scale / 2 + 3 * scale && Math.abs(p.y - y) < (height + 3) * scale; })) { pos = { x: x, y: y, w: width }; break; }
        }
      }
      pos = pos || {x: g[1], y: g[2], w: width}; placed.push(pos);
      var grp = mkLayer.querySelector('[data-c="' + c + '"]');
      if (!grp) { grp = document.createElementNS(NS, 'g'); grp.dataset.c = c; grp.setAttribute('tabindex', '0'); grp.setAttribute('role', 'button'); mkLayer.appendChild(grp); }
      grp.setAttribute('class', 'pm-mk' + (c === selC ? ' is-sel' : ''));
      grp.setAttribute('aria-label', c + ', ' + g[0] + ': ' + list.length + (list.length === 1 ? ' record (' : ' records (') + breakdown(info.n) + '). Open details.');
      grp.setAttribute('aria-expanded', String(c === selC)); grp.setAttribute('aria-controls', 'pm-country-panel');
      // Keep the focusable group itself stable through zoom, pan and filtering.
      grp.replaceChildren();
      var leader = document.createElementNS(NS, 'path'); leader.setAttribute('class', 'pm-leader'); leader.setAttribute('d', 'M' + g[1] + ',' + g[2] + 'L' + pos.x + ',' + pos.y); leader.setAttribute('vector-effect', 'non-scaling-stroke'); grp.appendChild(leader);
      var anchor = document.createElementNS(NS, 'circle'); anchor.setAttribute('class', 'pm-anchor'); anchor.setAttribute('cx', g[1]); anchor.setAttribute('cy', g[2]); anchor.setAttribute('r', 2 * scale); grp.appendChild(anchor);
      var t = document.createElementNS(NS, 'g'); t.setAttribute('transform', 'translate(' + pos.x + ' ' + pos.y + ') scale(' + scale + ')');
      ['pm-hit', 'pm-ring'].forEach(function (cl) { var box = document.createElementNS(NS, 'rect'); box.setAttribute('class', cl); box.setAttribute('x', -width / 2); box.setAttribute('y', -18); box.setAttribute('width', width); box.setAttribute('height', height); box.setAttribute('rx', 5); t.appendChild(box); });
      modes.forEach(function (m, i) { t.appendChild(shape(m, (i - (modes.length - 1) / 2) * 16)); });
      var text = document.createElementNS(NS, 'text'); text.setAttribute('text-anchor', 'middle'); text.setAttribute('y', 12); text.textContent = c; t.appendChild(text);
      grp.appendChild(t);
    });
    Array.from(mkLayer.children).forEach(function (g) { if (!present[g.dataset.c]) { if (g === document.activeElement) canvas.focus({preventScroll:true}); g.remove(); } });
    performance.measure('pm-marker-render', { start: started, end: performance.now() });
  }
  function svgPoint(evt) {
    var point = svg.createSVGPoint(); point.x = evt.clientX; point.y = evt.clientY;
    var local = point.matrixTransform(svg.getScreenCTM().inverse());
    return [local.x, local.y];
  }
  function setVB(v) {
    var w = Math.min(Math.max(v[2], VB0[2] / 8), VB0[2]), h = w * VB0[3] / VB0[2];
    var x = Math.min(Math.max(v[0], VB0[0]), VB0[0] + VB0[2] - w), y = Math.min(Math.max(v[1], VB0[1]), VB0[1] + VB0[3] - h);
    vb = [x, y, w, h]; svg.setAttribute('viewBox', vb.join(' '));
    mapEl.classList.toggle('is-zoomed', w < VB0[2] - .5);
    if (w >= VB0[2] - .5) panning = false;
    mapEl.classList.toggle('is-panning', panning);
    sec.querySelector('[data-zoom=pan]').setAttribute('aria-pressed', String(panning));
    sec.querySelector('[data-zoom=pan]').disabled = w >= VB0[2] - .5;
    sec.querySelector('[data-zoom=in]').disabled = w <= VB0[2] / 8 + .5;
    sec.querySelector('[data-zoom=out]').disabled = w >= VB0[2] - .5;
    sec.querySelector('[data-zoom=reset]').disabled = w >= VB0[2] - .5;
    drawMarkers(visible());
  }
  function zoom(f, cx, cy) {
    if (!svg) return;
    if (cx === undefined) { cx = vb[0] + vb[2] / 2; cy = vb[1] + vb[3] / 2; }
    var w = vb[2] * f, h = vb[3] * f; setVB([cx - (cx - vb[0]) * f, cy - (cy - vb[1]) * f, w, h]);
  }
  function showTip(c, x, y) {
    var list = byCountry(visible())[c]; if (!list) return;
    var s = summary(c, list);
    tip.innerHTML = '<strong>' + esc(D.geo[c][0]) + ' · ' + list.length + '</strong><span>' + esc(breakdown(s.n)) + '</span><span>' + esc(s.cats.join(', ')) + '</span>' + (s.years ? '<span>' + esc(s.years) + '</span>' : '');
    tip.hidden = false;
    var r = mapEl.getBoundingClientRect(), w = tip.offsetWidth, h = tip.offsetHeight;
    tip.style.left = Math.min(Math.max(x - r.left - w / 2, 6), r.width - w - 6) + 'px';
    tip.style.top = Math.max(4, Math.min(r.height - h - 4, y - r.top - h - 14 < 4 ? y - r.top + 16 : y - r.top - h - 14)) + 'px';
  }
  function hideTip() { tip.hidden = true; }

  // ── Country panel ──
  function openPanel(c, focus) {
    var list = byCountry(visible())[c]; if (!list) return;
    selC = c; countryMenu.value = c; var s = summary(c, list);
    panel.querySelector('.pm-panel-h').textContent = D.geo[c][0];
    var html = '<p class="pm-panel-sum">' + list.length + ' record' + (list.length === 1 ? '' : 's') + ' · ' + esc(breakdown(s.n)) + (s.years ? ' · ' + esc(s.years) : '') + '</p>';
    ORDER.forEach(function (m) {
      var part = list.filter(function (it) { return it.m === m; }); if (!part.length) return;
      html += '<h4><svg class="pm-key pm-key--' + m + '" viewBox="0 0 12 12" aria-hidden="true">' + (m === 'location' ? '<rect x="1.5" y="1.5" width="9" height="9"/>' : '<circle cx="6" cy="6" r="' + (m === 'remote' ? 4.2 : 5) + '"/>') + '</svg>' + esc(mLabel[m]) + '</h4><ul>';
      part.forEach(function (it) {
        html += '<li><a href="' + esc(it.u) + '">' + esc(it.t) + '</a> <small>' + esc(gLabel[it.k]) + (it.o ? ' · ' + esc(it.o) : '') + (it.d ? ' · ' + esc(it.d) : '') + ' · ' + esc(it.b) + (it.n ? ' · ' + esc(it.n) : '') + '</small></li>';
      });
      html += '</ul>';
    });
    panel.querySelector('.pm-panel-b').innerHTML = html;
    panel.hidden = false;
    if (svg) { svg.querySelectorAll('.pm-land path').forEach(function (p) { p.classList.toggle('sel', p.getAttribute('data-c') === c); }); mkLayer.querySelectorAll('.pm-mk').forEach(function (g) { g.classList.toggle('is-sel', g.dataset.c === c); g.setAttribute('aria-expanded', String(g.dataset.c === c)); }); }
    if (focus) focusVisible(panel.querySelector('.pm-close'));
  }
  // Keep restored focus inside the usable viewport, including short native-zoom
  // viewports. Explicit instant scrolling avoids a pending smooth focus scroll.
  function focusVisible(target) {
    if (!target || !target.isConnected) return;
    target.focus({preventScroll:true});
    function align() {
      if (document.activeElement !== target || !target.isConnected) return;
      var box = target.querySelector('.pm-hit') || target;
      var r = box.getBoundingClientRect();
      var inDialog = dialog.open && dialog.contains(target);
      var dr = inDialog ? dialog.getBoundingClientRect() : null;
      var top = inDialog ? dr.top + 8 : document.getElementById('nav').getBoundingClientRect().bottom + 8;
      var bottom = inDialog ? Math.min(dr.bottom, innerHeight) - 8 : innerHeight - 8;
      if (r.top < top || r.bottom > bottom) {
        var desired = top + Math.max(0, (bottom - top - r.height) / 2);
        (inDialog ? dialog : window).scrollBy({top:r.top - desired, behavior:'instant'});
      }
    }
    align(); requestAnimationFrame(align);
  }
  function closePanel(restore) {
    panel.hidden = true; selC = null; countryMenu.value = ''; hideTip();
    if (svg) { svg.querySelectorAll('.pm-land path.sel').forEach(function (p) { p.classList.remove('sel'); }); mkLayer.querySelectorAll('.pm-mk.is-sel').forEach(function (g) { g.classList.remove('is-sel'); g.setAttribute('aria-expanded', 'false'); }); }
    if (restore) focusVisible(lastFocus && document.contains(lastFocus) ? lastFocus : countryMenu);
  }
  panel.querySelector('.pm-close').addEventListener('click', function () { closePanel(true); });
  panel.addEventListener('keydown', function (e) { if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); closePanel(true); } });
  panel.addEventListener('click', function (e) { if (e.target.closest('a')) closePanel(false); });

  // ── Load the local world map when the section approaches the viewport ──
  function load() {
    if (svg || loading || !canvas) return;
    loading = true; performance.mark('pm-load-start');
    fetch(mapEl.getAttribute('data-src')).then(function (r) { if (!r.ok) throw new Error(r.status); return r.text(); }).then(function (txt) {
      canvas.innerHTML = txt;
      svg = canvas.querySelector('svg'); if (!svg) return;
      svg.setAttribute('class', 'pm-svg'); svg.setAttribute('aria-hidden', 'false'); svg.setAttribute('role', 'group');
      svg.setAttribute('aria-label', 'World map with markers for associated countries');
      svg.removeAttribute('fill'); svg.removeAttribute('fill-opacity');
      svg.setAttribute('preserveAspectRatio', 'xMidYMid meet');
      svg.querySelectorAll('.pm-land path').forEach(function (p) { p.setAttribute('aria-hidden', 'true'); });
      mkLayer = document.createElementNS(NS, 'g'); mkLayer.setAttribute('class', 'pm-markers'); svg.appendChild(mkLayer);
      setVB(VB0); wire(); performance.mark('pm-ready'); performance.measure('pm-initialize', 'pm-load-start', 'pm-ready');
    }).catch(function () { 
      // Also reached when a visitor leaves while the map is loading. Show the table now, but do not
      // remember it as the visitor's choice, and let "Map view" try again.
      loading = false; canvas.textContent = 'The map could not be loaded. The table lists every record. Choose "Map view" to try again.'; state.view = 'table'; update(true);
    });
  }
  function wire() {
    var drag = null, moved = false;
    svg.addEventListener('pointerdown', function (e) {
      if (!panning || e.button !== 0 || e.target.closest('.pm-mk')) return;
      drag = { x: e.clientX, y: e.clientY, vb: vb.slice(), scale: svg.getScreenCTM().a }; moved = false; svg.setPointerCapture(e.pointerId);
    });
    svg.addEventListener('pointermove', function (e) {
      if (drag) {
        var dx = (e.clientX - drag.x) / drag.scale, dy = (e.clientY - drag.y) / drag.scale;
        if (Math.abs(dx) + Math.abs(dy) > 1) moved = true;
        setVB([drag.vb[0] - dx, drag.vb[1] - dy, drag.vb[2], drag.vb[3]]); return;
      }
      var mk = e.target.closest('.pm-mk'), p = e.target.closest('.pm-land path.has');
      var c = mk ? mk.getAttribute('data-c') : p ? p.getAttribute('data-c') : null;
      if (c) showTip(c, e.clientX, e.clientY); else hideTip();
    });
    svg.addEventListener('pointerup', function () { drag = null; });
    svg.addEventListener('pointercancel', function () { drag = null; moved = false; });
    svg.addEventListener('lostpointercapture', function () { drag = null; });
    svg.addEventListener('pointerleave', hideTip);
    svg.addEventListener('click', function (e) {
      if (moved) { moved = false; return; }
      var mk = e.target.closest('.pm-mk'), p = e.target.closest('.pm-land path.has');
      var c = mk ? mk.getAttribute('data-c') : p ? p.getAttribute('data-c') : null;
      if (c) { lastFocus = mk || canvas; hideTip(); openPanel(c, true); } else closePanel(true);
    });
    svg.addEventListener('keydown', function (e) {
      var mk = e.target.closest('.pm-mk');
      if (mk && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); lastFocus = mk; hideTip(); openPanel(mk.getAttribute('data-c'), true); }
      else if (mk && e.key === 'Escape') { hideTip(); }
    });
    // Keyboard users have the complete marker name and Enter/Space details.
    // A large hover tooltip can otherwise obscure the focused mobile marker.
    svg.addEventListener('focusin', hideTip);
    svg.addEventListener('focusout', hideTip);
    svg.addEventListener('wheel', function (e) {
      if (!(e.ctrlKey || e.metaKey)) return; // ordinary scrolling is never captured
      e.preventDefault(); var pt = svgPoint(e); zoom(e.deltaY > 0 ? 1.25 : 0.8, pt[0], pt[1]);
    }, { passive: false });
    update();
  }

  // ── Controls ──
  ctl.addEventListener('click', function (e) {
    var b = e.target.closest('button'); if (!b) return;
    if (b.hasAttribute('data-mode')) state.mode = b.getAttribute('data-mode');
    else if (b.hasAttribute('data-k')) state.k = b.getAttribute('data-k');
    else if (b.hasAttribute('data-view')) { state.view = b.getAttribute('data-view'); if (state.view === 'map') load(); }
    else if (b.classList.contains('pm-clear')) { state.mode = 'all'; state.k = 'all'; }
    update();
  });
  sec.querySelectorAll('.pm-empty .pm-clear').forEach(function (b) { b.addEventListener('click', function () { state.mode = 'all'; state.k = 'all'; update(); }); });
  sec.querySelector('.pm-zoom').addEventListener('click', function (e) {
    var b = e.target.closest('button'); if (!b) return;
    var z = b.getAttribute('data-zoom');
    if (z === 'in') zoom(0.7); else if (z === 'out') zoom(1 / 0.7); else if (z === 'reset') setVB(VB0);
    else if (z === 'pan') { panning = !panning; mapEl.classList.toggle('is-panning', panning); b.setAttribute('aria-pressed', String(panning)); }
    else if (z === 'full') { if (dialog.open) closeFull(true); else openFull(b); }
  });
  function openFull(from) {
    if (!dialog.showModal) return;
    fullReturn = from || sec.querySelector('[data-zoom="full"]');
    dialog.querySelector('.pm-expanded-content').appendChild(widget);
    dialog.showModal();
    sec.querySelector('[data-zoom="full"]').setAttribute('aria-pressed', 'true');
    sec.querySelector('[data-zoom="full"]').setAttribute('aria-label', 'Close expanded map');
    dialog.querySelector('.pm-full-close').focus();
    requestAnimationFrame(function () { drawMarkers(visible()); });
  }
  function closeFull(restore) {
    if (!dialog.open) return;
    dialog.close(); home.after(widget);
    var b = sec.querySelector('[data-zoom="full"]'); b.setAttribute('aria-pressed', 'false'); b.setAttribute('aria-label', 'Expand map');
    if (restore && fullReturn) focusVisible(fullReturn);
    requestAnimationFrame(function () { drawMarkers(visible()); });
  }
  dialog.querySelector('.pm-full-close').addEventListener('click', function () { closeFull(true); });
  dialog.addEventListener('cancel', function (e) { e.preventDefault(); if (!panel.hidden) closePanel(true); else closeFull(true); });
  dialog.addEventListener('click', function (e) { if (e.target === dialog) { var r = dialog.getBoundingClientRect(); if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) closeFull(true); } });
  document.addEventListener('pointerdown', function (e) { if (!panel.hidden && !panel.contains(e.target) && !e.target.closest('.pm-mk, .pm-land path.has, #pm-country')) closePanel(false); });
  document.addEventListener('keydown', function (e) {
    if (e.key !== 'Escape' || e.defaultPrevented) return;
    if (!panel.hidden) { e.preventDefault(); closePanel(true); }
    else { hideTip(); if (panning) { panning = false; mapEl.classList.remove('is-panning'); sec.querySelector('[data-zoom=pan]').setAttribute('aria-pressed','false'); } }
  });
  countryMenu.addEventListener('change', function () {
    var country = this.value;
    if (country) {
      if (state.view === 'table') { state.view = 'map'; update(); }
      lastFocus = this; openPanel(country, true);
    } else closePanel(false);
  });
  window.addEventListener('hashchange', function () { if (location.hash === '#map') { load(); requestAnimationFrame(function () { drawMarkers(visible()); }); } else if (dialog.open) closeFull(false); });
  if ('ResizeObserver' in window) new ResizeObserver(function () { if (svg && svg.getBoundingClientRect().width) { hideTip(); drawMarkers(visible()); } }).observe(mapEl);
  mapEl.addEventListener('keydown', function (e) {
    if (!svg || e.target.closest('button')) return;
    var step = vb[2] * 0.1;
    if (e.key === '+' || e.key === '=') { e.preventDefault(); zoom(0.7); } else if (e.key === '-') { e.preventDefault(); zoom(1 / 0.7); }
    else if (mapEl.classList.contains('is-zoomed') && /^Arrow/.test(e.key)) {
      e.preventDefault();
      setVB([vb[0] + (e.key === 'ArrowRight' ? step : e.key === 'ArrowLeft' ? -step : 0), vb[1] + (e.key === 'ArrowDown' ? step : e.key === 'ArrowUp' ? -step : 0), vb[2], vb[3]]);
    }
  });

  // ── Print: complete table, then the exact screen state again ──
  var printState = null;
  window.addEventListener('beforeprint', function () {
    if (printState) return;
    printState = { stats: Array.from(sec.querySelectorAll('[data-stat]')).map(function (el) { return [el, el.textContent]; }), expanded: dialog.open, focus: document.activeElement, dialogScroll: dialog.scrollTop, pageScroll: [scrollX, scrollY], rows: rows.map(function (r) { return r.hidden; }), ww: wwItems.map(function (l) { return l.hidden; }) };
    printState.stats.forEach(function (pair) {
      var key = pair[0].dataset.stat;
      pair[0].textContent = key === 'countries' ? Object.keys(D.geo).length : D.items.filter(function (i) { return i.m === (key === 'online' ? 'online' : key); }).length;
    });
    if (dialog.open) { dialog.close(); home.after(widget); }
    rows.forEach(function (r) { r.hidden = false; }); wwItems.forEach(function (l) { l.hidden = false; });
  });
  window.addEventListener('afterprint', function () {
    if (!printState) return;
    rows.forEach(function (r, i) { r.hidden = printState.rows[i]; }); wwItems.forEach(function (l, i) { l.hidden = printState.ww[i]; });
    printState.stats.forEach(function (pair) { pair[0].textContent = pair[1]; });
    if (printState.expanded) { openFull(fullReturn); dialog.scrollTop = printState.dialogScroll; }
    if (printState.focus && printState.focus.isConnected) printState.focus.focus({preventScroll:true});
    window.scrollTo(printState.pageScroll[0], printState.pageScroll[1]);
    printState = null;
  });

  sec.classList.add('pm-js'); ctl.hidden = false; wrap.hidden = false;
  update();
  if ('IntersectionObserver' in window) {
    var io = new IntersectionObserver(function (es) { if (es.some(function (x) { return x.isIntersecting; })) { io.disconnect(); load(); } }, { rootMargin: '600px 0px' });
    io.observe(sec);
  } else load();
  if (location.hash === '#map') load();
})();
