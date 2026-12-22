/* Show the matching project detail while a profile search is active. */
(function () {
  var input = document.getElementById('pf-q');
  var projects = Array.prototype.slice.call(document.querySelectorAll('.xp-project'));
  if (!input || !projects.length) return;
  var before = null;
  input.addEventListener('input', function () {
    var term = input.value.trim().toLowerCase();
    if (term) {
      if (!before) before = projects.map(function (d) { return d.open; });
      projects.forEach(function (d) { d.open = d.textContent.toLowerCase().indexOf(term) !== -1; });
    } else if (before) {
      projects.forEach(function (d,i) { d.open = before[i]; }); before = null;
    }
  });
})();
