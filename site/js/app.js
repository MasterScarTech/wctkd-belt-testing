/* App shell: sign-in gate, top bar, tabs, hash router. */
(function () {
  const { h, fmtChicago } = window.TA_UI;
  const B = window.TA_BELTS, S = window.TA_STORE, V = window.TA_VIEWS, PG = window.TA_PROGRAM;
  const HOME = B.SLOTS.length ? 'slot/' + B.SLOTS[0].key : 'slot/none';   // Kumdo: one pool of students, no time tabs
  const root = document.getElementById('app');

  function tabs(route) {
    const count = (k) => S.state.students.filter((s) => S.slotOf(s) === k).length;
    const noTime = S.state.students.filter((s) => !S.slotOf(s)).length;
    const t = B.SLOTS.map((s) => ({ href: '#/slot/' + s.key, label: s.label, n: count(s.key), on: route[0] === 'slot' && route[1] === s.key }));
    if (noTime || PG.ONE_TIME || PG.BBL) t.push({ href: '#/slot/none', label: PG.STUDENTS_TAB, n: noTime, on: route[0] === 'slot' && route[1] === 'none' });
    t.push({ href: '#/groups', label: 'Testing Groups', n: S.state.groups.length, on: route[0] === 'groups', sep: true });
    t.push({ href: '#/review', label: 'Instructor Review', on: route[0] === 'review' });
    t.push({ href: '#/import', label: 'Import', on: route[0] === 'import' });
    t.push({ href: '#/days', label: 'Testing Days', on: route[0] === 'days', sep: true });
    if (!S.state.day) return h('nav.tabs', { 'aria-label': 'Sections' }, h('a.tab.on', { href: '#/days' }, 'Testing Days'));
    return h('nav.tabs', { 'aria-label': 'Sections' }, t.map((x) => h('a.tab' + (x.on ? '.on' : '') + (x.sep ? '.sep' : ''), { href: x.href }, x.label, x.n != null ? h('span.count', x.n) : null)));
  }

  function topbar() {
    const last = S.state.lastImport, day = S.state.day;
    const pill = h('span#sync.sync.' + S.sync.status, S.sync.status === 'saved' ? 'Saved' : S.sync.status === 'saving' ? 'Saving…' : S.sync.status === 'offline' ? `Offline · ${S.sync.waiting} waiting` : 'Sync problem');
    return h('header.topbar', h('div.brand', h('img', { src: 'assets/logo.png', alt: '' }), h('div', h('strong', PG.SOLO ? PG.APP : PG.APP + ' · ' + S.SCHOOL), h('small', (day ? day.name + ' · ' : '') + (last ? 'Last imported ' + fmtChicago(last.imported_at) : 'No import yet')))),
      h('div.top-right',
        h('a#day-chip.daychip' + (day && day.status === 'archived' ? '.arch' : ''), { href: '#/days', title: 'Testing days' }, h('span.dc-k', 'Testing day'), h('b', day ? day.name : 'None active'), day && day.status === 'archived' ? h('span.dc-flag', 'Archived') : null),
        pill, h('button.btn.small.ghost-light', { type: 'button', onclick: () => window.TA_AUTH.signOut() }, 'Sign out')));
  }

  function banner() {
    const d = S.state.day;
    if (d && d.status === 'archived') return h('div#day-banner.banner.arch.no-print', h('span', h('b', `Viewing archived testing day “${d.name}”`), ' · read-only: nothing can be changed here.'),
      h('button.btn.small', { type: 'button', onclick: async () => { await S.viewDay(null); location.hash = '#/days'; } }, 'Back to active testing day'));
    if (d && !S.state.canEdit) return h('div#day-banner.banner.no-print', h('span', 'Read-only access.'));
    return null;
  }

  let main = null;
  function route() {
    const r = (location.hash.replace(/^#\/?/, '') || HOME).split('/');
    return r;
  }
  function draw() {
    if (!S.state.loaded) return;
    const r = route();
    let page = document.getElementById('page');
    root.replaceChildren(...[topbar(), tabs(r), banner(), main = h('main#page')].filter(Boolean));
    if (!S.state.day || r[0] === 'days') V.days(main);
    else if (r[0] === 'slot') V.overview(main, r[1] === 'none' ? '' : r[1]);
    else if (r[0] === 'groups') V.groups(main, r[1]);
    else if (r[0] === 'review') V.review(main);
    else if (r[0] === 'import') V.import(main);
    else location.hash = '#/' + HOME;
  }

  S.listeners.add((what) => {
    if (what === 'sync') { const p = document.getElementById('sync'); if (p) { p.className = 'sync ' + S.sync.status; p.textContent = S.sync.status === 'saved' ? 'Saved' : S.sync.status === 'saving' ? 'Saving…' : S.sync.status === 'offline' ? `Offline · ${S.sync.waiting} waiting` : 'Sync problem'; } }
    else if (what === 'load') draw();
    else if (what === 'slots') { const t = document.querySelector('nav.tabs'); if (t) t.replaceWith(tabs(route())); }
  });
  window.addEventListener('hashchange', () => { document.body.classList.remove('noscroll'); document.querySelectorAll('.sheet-overlay').forEach((e) => e.remove()); draw(); window.scrollTo(0, 0); });

  (async function start() {
    document.title = PG.SOLO ? `${PG.APP} · ${PG.ORG}` : `${PG.APP} · ${S.SCHOOL} · ${PG.ORG}`;
    document.body.classList.toggle('kumdo', !!PG.KUMDO); document.body.classList.toggle('one-time', !!PG.ONE_TIME); document.body.classList.toggle('bbl', !!PG.BBL);
    root.replaceChildren(h('main.auth', h('p.muted', 'Loading…')));
    await window.TA_AUTH.gate(root);
    try { await S.load(); } catch (e) { root.replaceChildren(h('main.auth', h('p.error', 'Could not load the data: ' + e.message), h('button.btn.primary', { onclick: () => location.reload() }, 'Try again'))); return; }
    draw();
  })();
  window.TA_DEBUG = { draw };
})();
