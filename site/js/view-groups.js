/*
 * Testing Groups tab: pick a group, then a board of draggable student blocks.
 * Blocks show name / belt / age and the four A-B-C grade rows (one tap each). "Details" opens the testing-question
 * answers and the notes box. Positions are saved (testing_progress.board_x / board_y).
 * On a phone (narrow screen) the blocks stack in order instead of floating; drag is for iPad and desktop.
 * Block size (Small / Medium / Large) and spacing are a per-device choice (localStorage). Saved positions are in
 * "reference" units (a Large block = 320 wide), so a layout keeps its shape at every size and on every device.
 */
(function () {
  const { h, toast, fullName, debounce } = window.TA_UI;
  const B = window.TA_BELTS, S = window.TA_STORE, P = window.TA_PARTS, PG = window.TA_PROGRAM, ONE = PG.ONE_TIME;
  const REF_W = 320, SNAP = 10;
  const SIZES = { s: { label: 'Small', w: 224, font: 12 }, m: { label: 'Medium', w: 264, font: 14 }, l: { label: 'Large', w: 320, font: 17 } };
  const GAPS = { tight: { label: 'Tight', gap: 8 }, normal: { label: 'Normal', gap: 18 }, roomy: { label: 'Roomy', gap: 36 } };
  const PREF_KEY = 'wctkd-testing-board';
  const prefs = (() => { let p = {}; try { p = JSON.parse(localStorage.getItem(PREF_KEY) || '{}'); } catch (e) { p = {}; }
    return { size: SIZES[p.size] ? p.size : 'm', gap: GAPS[p.gap] ? p.gap : 'normal' }; })();   // default: Medium (more compact than before)
  const savePrefs = () => { try { localStorage.setItem(PREF_KEY, JSON.stringify(prefs)); } catch (e) { /* private mode: just this visit */ } };
  const scale = () => SIZES[prefs.size].w / REF_W;   // screen px per reference unit
  let refH = 360;   // tallest block in reference units (measured after drawing)
  let currentGroupId = null, zTop = 10;
  const isNarrow = () => window.matchMedia('(max-width: 700px)').matches;

  const membersOf = (gid) => S.state.students.filter((s) => S.progressOf(s.id).group_id === gid).sort(B.compareStudents);
  const slotOrder = (k) => { const i = B.SLOTS.findIndex((s) => s.key === k); return i < 0 ? 99 : i; };

  // Give every block without a saved position a spot in a grid (in belt/age order) and save it once. All in reference units.
  function ensurePositions(members, boardWidthPx) {
    const GAP = GAPS[prefs.gap].gap, W = REF_W, H = refH;
    const cols = Math.max(1, Math.floor((boardWidthPx / scale() + GAP) / (W + GAP)));
    const placed = members.filter((s) => S.progressOf(s.id).board_x != null);
    let i = 0;
    members.forEach((s) => {
      const p = S.progressOf(s.id); if (p.board_x != null) return;
      let x, y;
      do { x = (i % cols) * (W + GAP); y = Math.floor(i / cols) * (H + GAP); i++; }
      while (placed.some((q) => { const pq = S.progressOf(q.id); return Math.abs(pq.board_x - x) < W / 2 && Math.abs(pq.board_y - y) < H / 2; }));
      if (S.readOnly()) S.state.progress.set(s.id, Object.assign({}, S.progressOf(s.id), { board_x: x, board_y: y }));   // archived: place on screen only, never saved
      else S.setProgress(s.id, { board_x: x, board_y: y });
      placed.push(s);
    });
  }
  const place = (el, p) => { const f = scale(); el.style.left = Math.round((p.board_x || 0) * f) + 'px'; el.style.top = Math.round((p.board_y || 0) * f) + 'px'; };

  // ---------- one block ----------
  function card(s, ctx) {
    const p = S.progressOf(s.id), narrow = ctx.narrow;
    const el = h('article.card', { dataset: { id: s.id },
      onpointerdown: () => { if (!narrow) el.style.zIndex = ++zTop; } });   // the block you touch comes to the front
    const grip = h('header.card-head' + (narrow || S.readOnly() ? '' : '.draggable'),
      h('div.card-title', h('h3', fullName(s)), P.showedBox(s), h('div.card-sub', P.studentBelt(s), h('span.age', s.age == null ? '' : 'Age ' + s.age), P.manualTag(s))),
      narrow || S.readOnly() ? null : h('span.grip', { 'aria-hidden': 'true', title: 'Drag to move' }, '⠿'));
    const hasNotes = !!(p.notes && p.notes.trim());
    const locked = S.readOnly();
    if (!narrow) place(el, p);
    el.append(grip, h('div.card-time', ONE ? null : h('span.time-label', 'Time'), ONE ? null : P.timeControl(s), P.feeBox(s, true)), P.gradeRows(s.id, ctx.onGrade),
      h('footer.card-foot', h('button.btn.small', { type: 'button', onclick: () => ctx.openDetails(s.id) }, locked ? 'Details & notes' : hasNotes ? 'Details & notes •' : 'Details & notes'),
        locked ? null : h('button.btn.small.ghost', { type: 'button', title: 'Take out of this group', onclick: () => { S.assignGroup([s.id], null); toast(fullName(s) + ' removed from the group'); ctx.redraw(); } }, 'Remove')));
    if (!narrow && !locked) enableDrag(el, grip, s.id, ctx);
    return el;
  }

  function enableDrag(el, handle, id, ctx) {
    let start = null;
    handle.addEventListener('pointerdown', (e) => {
      if (e.button != null && e.button !== 0) return;
      const p = S.progressOf(id), f = scale();
      start = { px: e.clientX, py: e.clientY, x: (p.board_x || 0) * f, y: (p.board_y || 0) * f, f };
      handle.setPointerCapture(e.pointerId); el.classList.add('dragging'); e.preventDefault();
    });
    handle.addEventListener('pointermove', (e) => {
      if (!start) return;
      const x = Math.max(0, start.x + e.clientX - start.px), y = Math.max(0, start.y + e.clientY - start.py);
      el.style.left = x + 'px'; el.style.top = y + 'px'; ctx.fitBoard();
    });
    const end = (e) => {
      if (!start) return;
      const f = start.f;   // save in reference units
      const x = Math.max(0, Math.round((start.x + e.clientX - start.px) / f / SNAP) * SNAP), y = Math.max(0, Math.round((start.y + e.clientY - start.py) / f / SNAP) * SNAP);
      start = null; el.classList.remove('dragging');
      S.setProgress(id, { board_x: x, board_y: y }); place(el, { board_x: x, board_y: y }); ctx.fitBoard();
    };
    handle.addEventListener('pointerup', end); handle.addEventListener('pointercancel', end);
  }

  // ---------- details sheet (answers + notes), with previous / next student ----------
  function openSheet(ids, startId) {
    let i = Math.max(0, ids.indexOf(startId));
    const overlay = h('div.sheet-overlay'), box = h('div.sheet', { role: 'dialog', 'aria-modal': 'true' });
    overlay.append(box); document.body.append(overlay); document.body.classList.add('noscroll');
    let dirty = null;   // { id, ta, status } while the note box has text not yet sent
    const commit = () => { if (!dirty) return; const d = dirty; dirty = null; S.setProgress(d.id, { notes: d.ta.value }); d.status.textContent = 'Saved'; };
    const schedule = debounce(commit, 500);
    const close = () => { commit(); overlay.remove(); document.body.classList.remove('noscroll'); document.removeEventListener('keydown', onKey); redrawBoard(); };
    const onKey = (e) => { if (e.key === 'Escape') close(); };
    document.addEventListener('keydown', onKey);
    overlay.addEventListener('pointerdown', (e) => { if (e.target === overlay) close(); });
    const draw = () => {
      commit();
      const s = S.state.students.find((x) => x.id === ids[i]); const p = S.progressOf(s.id);
      const status = h('span.muted.small.note-status', p.notes ? 'Saved' : '');
      const ta = h('textarea#note-box', { rows: 6, readOnly: S.readOnly(), placeholder: 'Notes on this student\'s testing (instructors can read these later)…', 'aria-label': 'Notes', value: p.notes || '',
        oninput: () => { dirty = { id: s.id, ta, status }; status.textContent = 'Saving…'; schedule(); }, onblur: commit });
      box.replaceChildren(
        h('div.sheet-head', h('div', h('h2', fullName(s)), P.showedBox(s), h('div.card-sub', P.studentBelt(s), h('span.age', [s.age == null ? '' : 'Age ' + s.age, s.belt_size ? 'Belt size ' + s.belt_size : ''].filter(Boolean).join(' · ')), P.manualTag(s))),
          h('div.row-btns', s.manual && !S.readOnly() ? h('button.btn.small.edit-student', { type: 'button', onclick: () => { commit(); close(); window.TA_FORM.open({ student: s, onSaved: () => window.TA_DEBUG.draw() }); } }, 'Edit') : null,
            h('button.btn.icon', { type: 'button', 'aria-label': 'Close', onclick: close }, '✕'))),
        ONE ? '' : h('div.sheet-time', h('span.time-label', 'Testing time'), P.timeControl(s, () => { toast(`${fullName(s)} moved to ${B.slotLabel(S.slotOf(s))}`); })),
        h('div.sheet-time', P.beltControl(s, () => { toast(`${fullName(s)}: ${PG.RANK} set to ${S.beltOf(s)}`); draw(); }) || h('span'), h('span.muted.small', s.fee_method || (ONE ? '' : 'No payment method'))),
        h('div.sheet-time', P.feeBox(s)),
        P.gradeRows(s.id), s.manual ? h('p.muted.small', 'Added manually: no testing application, so no answers.') : P.answers(s),
        h('label.note-label', { for: 'note-box' }, 'Notes', status), ta,
        h('div.sheet-nav', h('button.btn', { type: 'button', disabled: i === 0, onclick: () => { i--; draw(); } }, '◀ Previous'),
          h('span.muted', `${i + 1} of ${ids.length}`),
          h('button.btn', { type: 'button', disabled: i === ids.length - 1, onclick: () => { i++; draw(); } }, 'Next ▶')));
    };
    draw();
  }

  let redrawBoard = () => {};

  // ---------- the tab ----------
  function render(root, routeGroupId) {
    const groups = S.state.groups.slice().sort((a, b) => slotOrder(a.slot) - slotOrder(b.slot) || a.name.localeCompare(b.name));
    if (routeGroupId && groups.some((g) => g.id === routeGroupId)) currentGroupId = routeGroupId;
    if (!groups.some((g) => g.id === currentGroupId)) currentGroupId = groups.length ? groups[0].id : null;

    const chips = h('nav.group-chips', { 'aria-label': 'Testing groups' },
      groups.map((g) => h('a.gchip' + (g.id === currentGroupId ? '.on' : ''), { href: '#/groups/' + g.id },
        h('span.gname', g.name), h('span.gcount', membersOf(g.id).length), B.slotLabel(g.slot) ? h('span.gslot', B.slotLabel(g.slot)) : null)),
      S.readOnly() ? null : h('button.btn.small', { type: 'button', onclick: async () => {
        const slotGuess = (groups.find((g) => g.id === currentGroupId) || {}).slot || '';
        const name = window.prompt(ONE ? 'Name for the new group (e.g. "Group B"):' : 'Name for the new group (e.g. "6 PM Group B"):', ''); if (!name) return;
        try { const g = await S.createGroup(name, slotGuess); location.hash = '#/groups/' + g.id; } catch (e) { toast(e.message, 'bad'); }
      } }, '＋ New group'));

    const group = groups.find((g) => g.id === currentGroupId);
    if (!group) {
      root.replaceChildren(h('section.groups', h('div.page-head', h('h2', 'Testing Groups')), chips,
        h('p.empty-state', S.readOnly() ? 'No groups in this testing day.' : (ONE ? 'No groups yet. Tick students on the Students tab and choose “＋ New group…” to make the first one.' : 'No groups yet. Tick students on a time tab and choose “＋ New group…” to make the first one.')))); return;
    }
    const members = membersOf(group.id);
    const graded = members.filter((s) => P.GRADES.every(([f]) => S.progressOf(s.id)[f])).length;
    const board = h('div.board.size-' + prefs.size);
    board.style.setProperty('--cw', SIZES[prefs.size].w + 'px'); board.style.setProperty('--cf', SIZES[prefs.size].font + 'px');
    const scroller = h('div.board-wrap', board);
    const narrow = isNarrow();
    const fitBoard = () => {
      if (narrow) { board.style.minHeight = ''; board.style.minWidth = ''; return; }
      let mx = 0, my = 0;
      board.querySelectorAll('.card').forEach((c) => { mx = Math.max(mx, c.offsetLeft + c.offsetWidth); my = Math.max(my, c.offsetTop + c.offsetHeight); });
      board.style.minHeight = (my + 120) + 'px'; board.style.minWidth = (mx + 40) + 'px';
    };
    const ctx = { narrow, fitBoard, openDetails: (id) => openSheet(members.map((m) => m.id), id),
      onGrade: () => head.querySelector('.progress-line').textContent = progressText(),
      redraw: () => { const y = window.scrollY; render(root, currentGroupId); window.scrollTo(0, y); } };
    const progressText = () => { const n = members.filter((s) => P.GRADES.every(([f]) => S.progressOf(s.id)[f])).length; return `${members.length} students · ${n} fully graded`; };
    redrawBoard = ctx.redraw;

    const head = h('div.page-head.group-head',
      h('div', h('h2', group.name), h('p.muted', h('span.progress-line', progressText()), B.slotLabel(group.slot) ? ' · ' + B.slotLabel(group.slot) : '', ' · ',
        S.readOnly() ? 'Read-only' : narrow ? `Blocks stack in ${PG.RANK} order on a phone` : 'Drag a block by its header to move it')),
      h('div.group-actions.no-print',
        h('label.board-pref', h('span', 'Block size'), h('select#board-size', { onchange: (e) => { prefs.size = e.target.value; savePrefs(); ctx.redraw(); } },
          Object.entries(SIZES).map(([k, v]) => h('option', { value: k, selected: k === prefs.size }, v.label)))),
        h('label.board-pref', h('span', 'Spacing'), h('select#board-gap', { onchange: (e) => {
          prefs.gap = e.target.value; savePrefs();
          if (!S.readOnly() && !narrow && members.length && window.confirm('Re-arrange the blocks in this group with the new spacing? (Tidy up)')) members.forEach((s) => S.setProgress(s.id, { board_x: null, board_y: null }));
          ctx.redraw(); } }, Object.entries(GAPS).map(([k, v]) => h('option', { value: k, selected: k === prefs.gap }, v.label)))),
        h('button.btn.small', { type: 'button', onclick: () => window.print() }, 'Print'),
        ...(S.readOnly() ? [] : [h('button.btn.small', { type: 'button', onclick: async () => { const n = window.prompt('Rename group:', group.name); if (!n || n.trim() === group.name) return; try { await S.renameGroup(group.id, n); ctx.redraw(); } catch (e) { toast(e.message, 'bad'); } } }, 'Rename'),
        narrow ? null : h('button.btn.small', { type: 'button', onclick: () => { members.forEach((s) => S.setProgress(s.id, { board_x: null, board_y: null })); ctx.redraw(); } }, 'Tidy up'),
        h('button.btn.small.danger', { type: 'button', onclick: async () => {
          if (!window.confirm(`Delete "${group.name}"? The ${members.length} students go back to no group; their grades and notes are kept.`)) return;
          try { await S.deleteGroup(group.id); ctx.redraw(); } catch (e) { toast(e.message, 'bad'); } } }, 'Delete group')])));

    root.replaceChildren(h('section.groups', head, chips,
      members.length ? scroller : h('p.empty-state', 'This group is empty. Tick students on a time tab and add them here.')));
    if (!members.length) return;
    const cards = members.map((s) => card(s, ctx)); board.append(...cards);
    if (!narrow) {
      // measure the tallest block at this size, then give new blocks a free spot (saved once) and put every block where it belongs
      refH = Math.max(200, Math.ceil(Math.max(...cards.map((c) => c.offsetHeight)) / scale()));
      ensurePositions(members, Math.max(scroller.clientWidth - 24, SIZES[prefs.size].w));
      cards.forEach((c, i) => place(c, S.progressOf(members[i].id)));
    }
    fitBoard();
  }

  window.TA_VIEWS = Object.assign(window.TA_VIEWS || {}, { groups: render });
})();
