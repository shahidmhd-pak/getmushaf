/* "Install app" on the landing pages. Wording comes from the page itself, so one script serves English and Urdu. */
(function () {
  // The installed app always shows the Mushaf, never a website page. On computers, Chrome and Edge move the page the
  // app was installed from into the new app window, usually without reloading it, so watch for that change as well.
  var appWindow = window.matchMedia('(display-mode: standalone)'), leaving = false;
  function openMushaf() {
    if (leaving) return;
    leaving = true;
    location.replace('/app/');
  }
  if (appWindow.matches || navigator.standalone === true) { openMushaf(); return; }
  var onChange = function (e) { if (e.matches) openMushaf(); };
  if (appWindow.addEventListener) appWindow.addEventListener('change', onChange);
  else if (appWindow.addListener) appWindow.addListener(onChange);   // older Safari

  if (!('serviceWorker' in navigator)) return;
  navigator.serviceWorker.register('/sw.js').catch(function () {});

  var box = document.querySelector('[data-install]');
  if (!box) return;
  var btn = box.querySelector('.js-install');
  var dl = box.querySelector('.js-download');
  var note = document.querySelector('.appnote');
  var ios = document.querySelector('.ios-help');
  var status = document.querySelector('.appstatus');

  var isIOS = /iphone|ipad|ipod/i.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);

  var deferred = null;
  function show() {
    btn.hidden = false;
    if (note) note.hidden = false;
    dl.classList.remove('gold');
    dl.classList.add('ghost');
  }

  function saveMushaf() {
    if (!status) return;
    status.hidden = false;
    status.textContent = status.getAttribute('data-saving');
    navigator.serviceWorker.ready.then(function (reg) {
      var ch = new MessageChannel();
      ch.port1.onmessage = function (m) {
        status.textContent = status.getAttribute(m.data && m.data.ok ? 'data-done' : 'data-later');
      };
      reg.active.postMessage({ type: 'save-mushaf' }, [ch.port2]);
    });
  }

  // Firefox never offers install to websites: on Android show its menu steps, on computers say how to get the app.
  var isFirefox = /firefox|fxios/i.test(navigator.userAgent) && !isIOS;
  if (isFirefox) {
    var ff = document.getElementById('ff-help');
    if (/android/i.test(navigator.userAgent) && ff) {
      show();
      btn.setAttribute('aria-controls', 'ff-help');
      var fx = ff.querySelector('.g-close');
      if (fx) fx.addEventListener('click', function () { ff.hidden = true; btn.setAttribute('aria-expanded', 'false'); btn.focus(); });
      btn.addEventListener('click', function () {
        ff.hidden = !ff.hidden;
        btn.setAttribute('aria-expanded', String(!ff.hidden));
        if (!ff.hidden) ff.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
      });
    } else {
      var d = document.querySelector('.ff-desk');
      if (d) d.hidden = false;
    }
    return;
  }

  if (isIOS) {
    show();
    var x = ios.querySelector('.g-close');
    if (x) x.addEventListener('click', function () { ios.hidden = true; btn.setAttribute('aria-expanded', 'false'); btn.focus(); });
    btn.setAttribute('aria-controls', 'ios-help');
    btn.addEventListener('click', function () {
      ios.hidden = !ios.hidden;
      btn.setAttribute('aria-expanded', String(!ios.hidden));
      if (!ios.hidden) ios.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    });
    return;
  }

  // Already installed (Chrome on Android and computers): say so instead of showing nothing.
  if (navigator.getInstalledRelatedApps) {
    navigator.getInstalledRelatedApps().then(function (apps) {
      if (apps && apps.length && !deferred && status) { status.hidden = false; status.textContent = status.getAttribute('data-installed'); }
    }).catch(function () {});
  }

  window.addEventListener('beforeinstallprompt', function (e) {
    e.preventDefault();
    deferred = e;
    if (status) status.hidden = true;
    show();
  });
  btn.addEventListener('click', function () {
    if (!deferred) return;
    deferred.prompt();
    deferred.userChoice.then(function (choice) {
      deferred = null;
      if (choice.outcome === 'accepted') btn.hidden = true;
    });
  });
  window.addEventListener('appinstalled', function () {
    btn.hidden = true;
    if (note) note.hidden = true;
    if (!leaving) saveMushaf();   // when the app window is already opening the Mushaf, that saves it
  });
})();
