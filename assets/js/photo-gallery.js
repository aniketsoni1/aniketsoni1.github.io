/* The stacked portraits also have an explicit keyboard and touch viewer. */
(function () {
  var stack = document.querySelector('.photo-stack-wrap');
  if (!stack) return;
  var photos = Array.prototype.slice.call(stack.querySelectorAll('img'));
  if (!photos.length) return;
  var launch = document.createElement('button');
  launch.type = 'button'; launch.className = 'photo-view'; launch.textContent = 'View photos';
  stack.parentElement.appendChild(launch);
  var dialog = document.createElement('dialog');
  dialog.className = 'photo-dialog'; dialog.setAttribute('aria-labelledby', 'photo-dialog-title');
  dialog.innerHTML = '<div class="photo-dialog-head"><h2 id="photo-dialog-title">Photos</h2><button type="button" data-photo-close>Close</button></div>' +
    '<img class="photo-dialog-image" alt=""><div class="photo-dialog-controls"><button type="button" data-photo-prev>Previous</button>' +
    '<span role="status" aria-live="polite"></span><button type="button" data-photo-next>Next</button></div>';
  document.body.appendChild(dialog);
  var image = dialog.querySelector('img'), caption = dialog.querySelector('[role="status"]');
  var close = dialog.querySelector('[data-photo-close]');
  var index = 0, previousOverflow = '', timer = null;
  function show(i) {
    index = (i + photos.length) % photos.length;
    image.src = photos[index].getAttribute('data-full-src') || photos[index].currentSrc || photos[index].src;
    image.alt = photos[index].alt;
    caption.textContent = 'Photo ' + (index + 1) + ' of ' + photos.length;
  }
  function open(i) {
    clearTimeout(timer); show(i);
    if (!dialog.open) {
      previousOverflow = document.body.style.overflow;
      document.body.style.overflow = 'hidden';
      dialog.showModal(); close.focus();
    }
  }
  launch.addEventListener('click', function () { open(0); });
  close.addEventListener('click', function () { dialog.close(); });
  dialog.querySelector('[data-photo-prev]').addEventListener('click', function () { show(index - 1); });
  dialog.querySelector('[data-photo-next]').addEventListener('click', function () { show(index + 1); });
  dialog.addEventListener('keydown', function (e) {
    if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') { e.preventDefault(); show(index + (e.key === 'ArrowLeft' ? -1 : 1)); }
  });
  dialog.addEventListener('click', function (e) { if (e.target === dialog) dialog.close(); });
  dialog.addEventListener('close', function () { document.body.style.overflow = previousOverflow; launch.focus(); });
  stack.querySelectorAll('.photo-win').forEach(function (win) {
    win.addEventListener('click', function () { clearTimeout(timer); timer = setTimeout(function () { stack.insertBefore(win, stack.firstChild); }, 200); });
    win.addEventListener('dblclick', function () { open(photos.indexOf(win.querySelector('img'))); });
  });
})();
