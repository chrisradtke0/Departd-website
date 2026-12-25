// Departd — departd.app. Progressive enhancement only: every page reads fully without this file.
(function () {
  // ---- Mobile menu ----
  var btn = document.querySelector('.menu-btn');
  var menu = document.getElementById('mobile-menu');
  if (btn && menu) {
    var setOpen = function (open) {
      menu.classList.toggle('open', open);
      btn.setAttribute('aria-expanded', String(open));
      btn.setAttribute('aria-label', open ? 'Close menu' : 'Open menu');
    };
    btn.addEventListener('click', function () { setOpen(!menu.classList.contains('open')); });
    menu.addEventListener('click', function (e) { if (e.target.closest('a')) setOpen(false); });
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape') setOpen(false); });
  }

  // ---- Hero phone: the overnight story (Pro). Scene 0 is already in the HTML. ----
  var screen = document.querySelector('.screen');
  if (!screen) return;
  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var scenes = [
    { time: '6:50', delta: 'On schedule', tone: 'good', note: '10:40 PM — You open Departd before bed. Wake time set for your 8:30 meeting, rain included.' },
    { time: '6:50', delta: 'On schedule', tone: 'good', note: '1:30 AM — Traffic checked. No change needed.' },
    { time: '6:38', delta: '12 min earlier', tone: 'amber', note: '3:14 AM — Heavier traffic on the drive downtown. Alarm moved up 12 minutes.' },
    { time: '6:38', delta: '12 min earlier', tone: 'good', note: '6:38 AM — Up on time. You’ll still make the meeting.' }
  ];
  var el = function (name) { return screen.querySelector('[data-scene="' + name + '"]'); };
  var timeEl = el('time'), deltaEl = el('delta'), chipEl = el('chip'), noteEl = el('note');
  var dots = [el('dot'), el('dot2')];
  var bars = screen.querySelectorAll('.progress i');

  function render(i, animate) {
    var s = scenes[i];
    if (timeEl.firstChild.nodeValue !== s.time) {
      timeEl.firstChild.nodeValue = s.time;
      if (animate) restart(timeEl);
    }
    deltaEl.textContent = s.delta;
    chipEl.textContent = s.delta === 'On schedule' ? 'On schedule' : s.delta + ' than planned';
    if (noteEl.textContent !== s.note) {
      noteEl.textContent = s.note;
      if (animate) restart(noteEl);
    }
    dots.forEach(function (d) { d.classList.toggle('amber', s.tone === 'amber'); });
    bars.forEach(function (b, j) { b.classList.toggle('on', j <= i); });
  }
  function restart(node) {
    node.classList.remove('fade');
    void node.offsetWidth; // reflow so the animation replays
    node.classList.add('fade');
  }

  if (reduce) { render(2, false); return; }
  var tick = 0;
  setInterval(function () {
    if (document.hidden) return;
    tick = (tick + 1) % scenes.length;
    render(tick, true);
  }, 3000);
})();
