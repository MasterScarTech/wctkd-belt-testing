/*
 * Instructor Review: READ-ONLY. Scores are condensed into clusters:
 *   - one KEY cluster at the top = every testing group combined (ungrouped students are NOT counted in it),
 *   - one cluster per testing group (group name + time), and an "Ungrouped" cluster per testing time.
 * A collapsed cluster shows, for Forms / Self-Defense / Sparring / Board Breaking, the A/B/C counts, how many are
 * still ungraded, and an average letter (A=3, B=2, C=1, rounded to the nearest letter), plus a short notes summary.
 * Expanding a cluster lists its students with grades, fee, and their full notes. Nothing here writes to the database.
 */
(function () {
  const { h, fullName } = window.TA_UI;
  const B = window.TA_BELTS, S = window.TA_STORE, P = window.TA_PARTS, ONE = window.TA_PROGRAM.ONE_TIME;
  let filter = { slot: 'all', ungrouped: 'activity' };   // activity = ungrouped students with a note or a grade
  const open = new Set();                                  // expanded cluster ids ('key', group id, 'u:<slot>')
  const VAL = { A: 3, B: 2, C: 1 };
  const slotIdx = (k) => { const i = B.SLOTS.findIndex((x) => x.key === k); return i < 0 ? 99 : i; };
  const hasNote = (p) => !!(p.notes && p.notes.trim());
  const hasActivity = (s) => { const p = S.progressOf(s.id); return hasNote(p) || P.GRADES.some(([f]) => p[f]); };

  // ---------- calculations ----------
  function score(students) {
    return P.GRADES.map(([field, label]) => {
      const c = { A: 0, B: 0, C: 0 }; let sum = 0;
      students.forEach((s) => { const g = S.progressOf(s.id)[field]; if (VAL[g]) { c[g]++; sum += VAL[g]; } });
      const graded = c.A + c.B + c.C, avg = graded ? sum / graded : null;
      return { field, label, c, graded, ungraded: students.length - graded, avg: avg == null ? null : avg >= 2.5 ? 'A' : avg >= 1.5 ? 'B' : 'C' };
    });
  }
  function snippet(text, n) {
    const t = text.trim().replace(/\s+/g, ' '); const first = (t.match(/^.*?[.!?](\s|$)/) || [t])[0].trim();
    const s = first.length <= n ? first : first.slice(0, n).replace(/\s+\S*$/, '');
    return s.length < t.length ? s + ' …' : s;
  }
  // Short, readable notes summary: how many students have notes, then the start of each note (first 3), "+N more".
  function notesSummary(students, max = 3) {
    const withNotes = students.filter((s) => hasNote(S.progressOf(s.id)));
    if (!withNotes.length) return h('div.cl-notes.empty-notes', h('span.muted', students.length ? 'No notes yet.' : 'No students.'));
    return h('div.cl-notes',
      h('p.cl-notes-count', `${withNotes.length} of ${students.length} student${students.length === 1 ? ' has' : 's have'} notes`),
      h('ul', withNotes.slice(0, max).map((s) => h('li', h('b', s.first_name + ': '), snippet(S.progressOf(s.id).notes, 90)))),
      withNotes.length > max ? h('p.muted.small', `+ ${withNotes.length - max} more (expand to read all)`) : null);
  }

  // ---------- pieces ----------
  function scoreRow(r) {
    return h('div.sc-row',
      h('span.sc-label', r.label),
      h('span.sc-bar', { 'aria-hidden': 'true' }, [['A', r.c.A], ['B', r.c.B], ['C', r.c.C], ['U', r.ungraded]].map(([g, n]) => {
        if (!n) return null; const seg = h('i.sc-' + g); seg.style.flexGrow = String(n); return seg;   // set via JS (the CSP blocks style="" attributes)
      })),
      h('span.sc-counts', h('b.sc-A', r.c.A + 'A'), ' / ', h('b.sc-B', r.c.B + 'B'), ' / ', h('b.sc-C', r.c.C + 'C'),
        r.ungraded ? h('span.sc-un', ` · ${r.ungraded} ungraded`) : null),
      h('span.sc-avg', r.avg ? ['avg ', h('b.avgchip.g' + r.avg, r.avg)] : h('span.muted', 'avg –')));
  }
  function studentRow(s, groupName) {
    const p = S.progressOf(s.id);
    return h('article.rstu',
      h('header', h('h4', fullName(s), P.manualTag(s)), P.showedLine(p), P.studentBelt(s),
        h('span.meta', [s.age == null ? '' : 'Age ' + s.age, B.slotLabel(S.slotOf(s)), groupName].filter(Boolean).join(' · ')),
        h('span.meta.fee-line', p.fee_done ? '✓ Fee ran/received ' + P.feeByText(p) : '☐ Fee not marked')),
      P.gradePills(p),
      hasNote(p) ? h('p.rnote', p.notes) : h('p.rnote.empty', 'No notes'));
  }
  function cluster({ id, kind, title, sub, students, body, rerender }) {
    const isOpen = open.has(id), list = students;
    const toggle = () => { isOpen ? open.delete(id) : open.add(id); rerender(); };
    const graded = list.filter((s) => P.GRADES.every(([f]) => S.progressOf(s.id)[f])).length;
    return h('section.cluster.' + kind + (isOpen ? '.open' : ''), { id: 'cl-' + id, dataset: { cluster: id } },
      h('button.cl-head', { type: 'button', 'aria-expanded': isOpen ? 'true' : 'false', onclick: toggle },
        h('span.cl-title', h('h3', title), h('span.cl-sub', [sub, `${list.length} student${list.length === 1 ? '' : 's'}`, `${graded} fully graded`].filter(Boolean).join(' · '))),
        h('span.cl-toggle', kind === 'key' ? (isOpen ? 'Hide groups ▴' : 'Show by group ▾') : (isOpen ? 'Hide students ▴' : 'Show students ▾'))),
      h('div.cl-summary', h('div.cl-scores', score(list).map(scoreRow)), notesSummary(list, kind === 'key' ? 4 : 3)),
      isOpen ? h('div.cl-body', body()) : null);
  }

  function render(root) {
    const rerender = () => render(root);
    const groups = S.state.groups.slice()
      .filter((g) => filter.slot === 'all' || g.slot === filter.slot)
      .sort((a, b) => slotIdx(a.slot) - slotIdx(b.slot) || a.name.localeCompare(b.name));
    const members = (g) => S.state.students.filter((s) => S.progressOf(s.id).group_id === g.id && P.homeOk(s)).sort(B.compareStudents);
    const grouped = groups.map((g) => ({ g, list: members(g) }));
    const allGrouped = grouped.flatMap((x) => x.list);
    const groupIds = new Set(S.state.groups.map((g) => g.id));
    const ungroupedBySlot = [...B.SLOTS.map((x) => x.key), ''].map((k) => ({ k, list: S.state.students
      .filter((s) => !groupIds.has(S.progressOf(s.id).group_id) && P.homeOk(s) && (S.slotOf(s) || '') === k && (filter.ungrouped === 'all' || hasActivity(s)))
      .sort(B.compareStudents) }))
      .filter((x) => x.list.length && (filter.slot === 'all' || x.k === filter.slot));

    const rollup = () => h('div.rollup-wrap', h('table.rollup',
      h('thead', h('tr', h('th', 'Group'), ONE ? null : h('th', 'Time'), h('th', 'Students'), P.GRADES.map(([, l]) => h('th', l)), h('th', 'Notes'))),
      h('tbody', grouped.map(({ g, list }) => {
        const sc = score(list);
        return h('tr', h('td.rg', h('button.linkbtn', { type: 'button', onclick: () => { open.add(g.id); rerender(); const el = document.getElementById('cl-' + g.id); if (el) el.scrollIntoView({ block: 'start', behavior: 'smooth' }); } }, g.name)),
          ONE ? null : h('td', { 'data-label': 'Time' }, B.slotLabel(g.slot)), h('td', { 'data-label': 'Students' }, String(list.length)),
          sc.map((r) => h('td.rc', { 'data-label': r.label }, h('span', `${r.c.A}A ${r.c.B}B ${r.c.C}C`, r.ungraded ? h('span.sc-un', ` · ${r.ungraded}–`) : null, r.avg ? h('b.avgchip.g' + r.avg, r.avg) : null))),
          h('td', { 'data-label': 'Notes' }, String(list.filter((s) => hasNote(S.progressOf(s.id))).length)));
      }))),
      h('p.muted.small', 'Tap a group name to open its cluster. "–" = not graded yet. Ungrouped students are not counted here.'));

    const sel = (value, opts, on, label) => h('select', { 'aria-label': label, onchange: (e) => { on(e.target.value); rerender(); } }, opts.map(([v, l]) => h('option', { value: v, selected: v === value }, l)));
    const allIds = ['key', ...grouped.map((x) => x.g.id), ...ungroupedBySlot.map((x) => 'u:' + x.k)];
    root.replaceChildren(h('section.review',
      h('div.page-head', h('h2', 'Instructor Review'), h('p.muted', 'Read-only: scores and notes by testing group' + (S.state.day ? ' · ' + S.state.day.name : '') + '. Nothing can be changed here.')),
      h('div.toolbar.no-print',
        ONE ? null : sel(filter.slot, [['all', 'All times'], ...B.SLOTS.map((s) => [s.key, s.label])], (v) => { filter.slot = v; }, 'Testing time'),
        P.homeFilterSelect(rerender),
        sel(filter.ungrouped, [['activity', 'Ungrouped: only with notes or grades'], ['all', 'Ungrouped: everyone']], (v) => { filter.ungrouped = v; }, 'Ungrouped students'),
        h('button.btn.small', { type: 'button', onclick: () => { allIds.forEach((i) => open.add(i)); rerender(); } }, 'Expand all'),
        h('button.btn.small', { type: 'button', onclick: () => { open.clear(); rerender(); } }, 'Collapse all'),
        h('button.btn.small', { type: 'button', onclick: () => window.print() }, 'Print')),
      cluster({ id: 'key', kind: 'key', title: 'All groups combined', sub: `${grouped.length} group${grouped.length === 1 ? '' : 's'}` + (filter.slot === 'all' ? '' : ' · ' + B.slotLabel(filter.slot)),
        students: allGrouped, rerender, body: () => grouped.length ? rollup() : h('p.muted', 'No testing groups yet.') }),
      grouped.length || ungroupedBySlot.length ? h('div.cluster-list',
        grouped.map(({ g, list }) => cluster({ id: g.id, kind: 'grp', title: g.name, sub: B.slotLabel(g.slot) || '', students: list, rerender,
          body: () => list.length ? h('div.rstu-list', list.map((s) => studentRow(s, ''))) : h('p.muted', 'No students in this group.') })),
        ungroupedBySlot.map(({ k, list }) => cluster({ id: 'u:' + k, kind: 'ungrp', title: 'Ungrouped', sub: (B.slotLabel(k) ? B.slotLabel(k) + ' · ' : '') + 'not in the totals above', students: list, rerender,
          body: () => h('div.rstu-list', list.map((s) => studentRow(s, 'No group'))) })))
        : h('p.empty-state', 'Nothing to review yet. Make testing groups and enter grades or notes; they show up here.')));
  }
  window.TA_VIEWS = Object.assign(window.TA_VIEWS || {}, { review: render });
})();
