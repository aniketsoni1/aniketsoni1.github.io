/* Archive search for /blog/. Without JavaScript the full list stays visible.
   ?q=word in the address starts with that search, so a tag in an article can link to it. */
(function () {
  'use strict';
  var tools = document.querySelector('[data-archive-tools]');
  var list = document.querySelector('[data-archive]');
  if (!tools || !list) return;
  var input = tools.querySelector('input');
  var status = document.getElementById('archive-count');
  var items = Array.prototype.slice.call(list.children);
  var rows = items.filter(function (li) { return li.classList.contains('archive-row'); });
  // What a visitor can read in the row, plus the edition's tags. All other headlines of
  // the edition are added from /blog/search.json when the search is first used.
  var texts = rows.map(function (li) { return (li.textContent + ' ' + li.getAttribute('data-t')).toLowerCase(); });
  var FIRST = 30;
  var more = document.createElement('button');
  more.type = 'button';
  more.className = 'archive-more';
  list.parentNode.insertBefore(more, list.nextSibling);
  var expanded = false;

  var asked = false;
  function loadHeadlines() {
    if (asked || !window.fetch) return;
    asked = true;
    fetch(list.getAttribute('data-headlines')).then(function (r) { return r.ok ? r.json() : null; }).then(function (all) {
      if (!all) return;
      rows.forEach(function (li, i) { texts[i] += ' ' + String(all[li.querySelector('a').getAttribute('href')] || '').toLowerCase(); });
      apply();
    }).catch(function () { /* the visible text and tags still work */ });
  }

  // Match the start of a word; one- and two-letter words must match completely ("ai" is not "daily").
  function finder(word) {
    var safe = word.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    return new RegExp('(^|[^a-z0-9])' + safe + (word.length < 3 ? '([^a-z0-9]|$)' : ''));
  }

  function apply() {
    var words = input.value.toLowerCase().split(/\s+/).filter(Boolean).map(finder);
    if (words.length) loadHeadlines();
    var hits = 0;
    rows.forEach(function (li, i) {
      var ok = words.every(function (w) { return w.test(texts[i]); });
      if (ok) hits += 1;
      li.hidden = !ok || (!words.length && !expanded && hits > FIRST);
    });
    // A month heading is shown only when one of its editions is shown.
    var month = null;
    items.forEach(function (li) {
      if (li.hasAttribute('data-month')) { month = li; month.hidden = true; } else if (!li.hidden && month) { month.hidden = false; }
    });
    more.hidden = !!words.length || expanded || rows.length <= FIRST;
    more.textContent = 'Show all ' + rows.length + ' editions';
    status.textContent = words.length ? (hits ? hits + ' of ' + rows.length + ' editions match' : 'No edition matches. Try one shorter word.') : '';
  }

  more.addEventListener('click', function () {
    var next = rows[FIRST];
    expanded = true;
    apply();
    if (next) next.querySelector('a').focus();
  });
  input.addEventListener('focus', loadHeadlines);
  input.addEventListener('input', apply);
  Array.prototype.forEach.call(document.querySelectorAll('.cloud-tag[data-tag]'), function (a) {
    a.addEventListener('click', function (e) {
      if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      e.preventDefault();
      input.value = a.getAttribute('data-tag');
      apply();
      input.focus();
    });
  });
  var q = /[?&]q=([^&#]*)/.exec(location.search);
  if (q) { try { input.value = decodeURIComponent(q[1].replace(/\+/g, ' ')); } catch (e) { /* keep empty */ } }
  tools.hidden = false;
  apply();
}());
