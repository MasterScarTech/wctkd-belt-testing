/* Overview tab for one testing time: sorted list, checkboxes, "add to group" bar. */
(function () {
  const { h, toast, fullName } = window.TA_UI;
  const B = window.TA_BELTS, S = window.TA_STORE, P = window.TA_PARTS, PG = window.TA_PROGRAM;
  const ONE = PG.ONE_TIME, NOSIZE = PG.ONE_TIME || PG.BBL;   // Kumdo: no time / size columns. Black Belt Level: no belt size.   // Kumdo: one testing time, so no time column, no size column, no "move to time"

  const selection = new Set();           // student ids ticked, kept while switching tabs
  const open = new Set();                // student ids whose answers are showing
  let query = '';

  function studentsFor(slot) {
    return S.state.students.filter((s) => S.slotOf(s) === slot && P.homeOk(s)).sort(B.compareStudents);
  }
  const groupName = (id) => { const g = S.state.groups.find((x) => x.id === id); return g ? g.name : ''; };

  function row(s, redraw) {
    const p = S.progressOf(s.id), gname = p.group_id ? groupName(p.group_id) : '';
    const sel = selection.has(s.id);
    const locked = S.readOnly();
    const cb = locked ? null : h('input', { type: 'checkbox', checked: sel, 'aria-label': 'Select ' + fullName(s), onchange: (e) => { e.target.checked ? selection.add(s.id) : selection.delete(s.id); redraw(true); } });
    const expanded = open.has(s.id);
    return h('div.row' + (sel ? '.sel' : ''), { dataset: { id: s.id } },
      h('label.cell.check', cb),
      h('div.cell.who', h('button.namebtn', { type: 'button', 'aria-expanded': expanded ? 'true' : 'false', onclick: () => { expanded ? open.delete(s.id) : open.add(s.id); redraw(true); } },
        h('span.name', fullName(s)), h('span.caret', expanded ? '▴' : '▾')), P.manualTag(s), P.showedBox(s, () => redraw(true))),
      h('div.cell.belt-cell', P.studentBelt(s)),
      h('div.meta-wrap',
        ONE ? null : h('div.cell.timecell', h('span.k', 'Time'), P.timeControl(s, (k) => { toast(`${fullName(s)} moved to ${B.slotLabel(k)}`); redraw(true); })),
        h('div.cell.agecell', h('span.k', 'Age'), s.age == null ? '–' : s.age),
        NOSIZE ? null : h('div.cell.size', h('span.k', 'Belt size'), s.belt_size || '–'),
        h('div.cell.pay', h('span.k', ONE ? 'Fee' : 'Payment'), ONE && !s.fee_method ? null : h('span.paytext', s.fee_method || '–'), P.feeBox(s)),
        h('div.cell.grp', gname ? h('span.group-tag', gname) : h('span.muted', 'No group'))),
      expanded ? h('div.detail', P.beltControl(s, () => { toast(`${fullName(s)}: ${PG.RANK} set to ${S.beltOf(s)}`); redraw(true); }), s.manual ? h('p.muted.small', 'Added manually: no testing application, so no answers.') : P.answers(s), h('p.contact', [s.email, s.phone].filter(Boolean).join(' · ')),
        s.manual && !locked ? h('button.btn.small.edit-student', { type: 'button', onclick: () => window.TA_FORM.open({ student: s, onSaved: () => window.TA_DEBUG.draw() }) }, 'Edit / delete') : null) : null);
  }

  function actionBar(currentSlot, redraw) {
    if (!selection.size || S.readOnly()) return null;
    const groups = S.state.groups.slice().sort((a, b) => (a.slot === currentSlot ? 0 : 1) - (b.slot === currentSlot ? 0 : 1) || a.name.localeCompare(b.name));
    const sel = h('select#group-pick', { 'aria-label': 'Testing group' },
      h('option', { value: '' }, 'Choose a group…'),
      groups.map((g) => h('option', { value: g.id }, B.slotLabel(g.slot) ? `${g.name} (${B.slotLabel(g.slot)})` : g.name)),
      h('option', { value: '__new' }, '＋ New group…'));
    const nameIn = h('input#new-group-name', { type: 'text', placeholder: 'Group name', maxlength: 60, hidden: true });
    sel.addEventListener('change', () => {
      nameIn.hidden = sel.value !== '__new';
      if (!nameIn.hidden) { nameIn.value = suggestName(currentSlot); nameIn.focus(); nameIn.select(); }
    });
    const go = h('button#add-to-group.btn.primary', { type: 'button', onclick: async () => {
      let gid = sel.value; if (!gid) return toast('Pick a group first', 'bad');
      try {
        if (gid === '__new') { const g = await S.createGroup(nameIn.value, currentSlot); gid = g.id; }
        const ids = [...selection]; S.assignGroup(ids, gid);
        const gname = groupName(gid); selection.clear();
        toast(`Added ${ids.length} to ${gname}`); redraw(true);
      } catch (e) { toast(e.message, 'bad'); }
    } }, 'Add to group');
    const timeSel = h('select#time-pick', { 'aria-label': 'Move to testing time' }, h('option', { value: '' }, 'Move to time…'), B.SLOTS.map((x) => h('option', { value: x.key }, x.label)));
    const goTime = h('button#change-time.btn', { type: 'button', onclick: () => {
      if (!timeSel.value) return toast('Pick a testing time first', 'bad');
      const ids = [...selection]; S.setSlot(ids, timeSel.value); selection.clear();
      toast(`Moved ${ids.length} to ${B.slotLabel(timeSel.value)}`); redraw(true);
    } }, 'Change time');
    return h('div#actionbar', h('strong', `${selection.size} selected`), h('div.ab-group', sel, nameIn, go), ONE ? null : h('div.ab-group', timeSel, goTime),
      selection.size ? h('button.btn.link', { type: 'button', onclick: () => { selection.clear(); redraw(true); } }, 'Clear') : null);
  }
  function suggestName(slot) {
    const base = ONE ? '' : B.slotLabel(slot), used = new Set(S.state.groups.map((g) => g.name));
    for (let i = 0; i < 26; i++) { const n = `${base ? base + ' ' : ''}Group ${String.fromCharCode(65 + i)}`; if (!used.has(n)) return n; }
    return (base ? base + ' ' : '') + 'Group';
  }

  function render(root, slot) {
    const all = studentsFor(slot);
    const q = query.trim().toLowerCase();
    const list = q ? all.filter((s) => fullName(s).toLowerCase().includes(q)) : all;
    const inGroup = all.filter((s) => S.progressOf(s.id).group_id).length;
    const showed = all.filter((s) => S.progressOf(s.id).showed).length;
    const unknown = all.filter((s) => !B.beltInfo(S.beltOf(s)).known).length;
    const visibleIds = list.map((s) => s.id);
    const allTicked = visibleIds.length && visibleIds.every((id) => selection.has(id));
    const redraw = () => { const y = window.scrollY; render(root, slot); window.scrollTo(0, y); };
    const search = h('input#search', { type: 'search', placeholder: 'Find a student…', value: query, 'aria-label': 'Find a student',
      oninput: (e) => { query = e.target.value; const pos = e.target.selectionStart; render(root, slot); const n = document.getElementById('search'); n.focus(); n.setSelectionRange(pos, pos); } });
    root.replaceChildren(
      h('section.overview',
        h('div.page-head', h('h2', ONE ? 'Kumdo students' : PG.BBL ? (B.SLOTS.find((s) => s.key === slot) || { long: 'No testing time yet' }).long + (P.homeFilter.get() ? ' · ' + P.homeFilter.get() : '') : (B.SLOTS.find((s) => s.key === slot) || { long: 'No testing time recognised' }).long),
          h('p.muted', `${all.length} students · ${inGroup} in a group · ${showed} showed` + (unknown ? ` · ` : ''), unknown ? h('span.flagtext', `${unknown} with an unknown ${PG.RANK}`) : null,
            ` · Lowest ${PG.RANK} first, then youngest`),
          h('div.head-actions.no-print', h('button.btn.small', { type: 'button', onclick: () => window.print() }, 'Print'),
            S.readOnly() ? null : h('button#add-student.btn.primary', { type: 'button', onclick: () => window.TA_FORM.open({ slot, onSaved: () => window.TA_DEBUG.draw() }) }, '＋ Add student'))),
        h('div.toolbar' + (S.readOnly() ? '.no-select' : ''),
          S.readOnly() ? null : h('label.selall', h('input', { type: 'checkbox', checked: allTicked, disabled: !visibleIds.length, onchange: (e) => { visibleIds.forEach((id) => e.target.checked ? selection.add(id) : selection.delete(id)); redraw(true); } }), ' Select all'),
          search, P.homeFilterSelect(() => redraw(true))),
        all.length === 0 ? h('p.empty-state', ONE ? 'No students yet. Import the sign-up CSV or add a student.' : 'Nobody is in this time.') : null,
        h('div.table', h('div.row.head', h('div.cell.check'), h('div.cell.who', 'Student'), h('div.cell.belt-cell', 'Current ' + PG.RANK), h('div.meta-wrap', ONE ? null : h('div.cell.timecell', 'Testing time'), h('div.cell.agecell', 'Age'), NOSIZE ? null : h('div.cell.size', 'Belt size'), h('div.cell.pay', ONE ? 'Testing fee' : 'Payment'), h('div.cell.grp', 'Group'))),
          list.map((s) => row(s, redraw))),
        q && !list.length ? h('p.empty-state', 'No one matches that search.') : null),
      actionBar(slot, redraw) || '');   // (replaceChildren would print a null as text)
  }

  window.TA_VIEWS = Object.assign(window.TA_VIEWS || {}, { overview: render, selection });
})();
