/* Reusable pieces: belt chip, grade buttons, student details sheet. */
(function () {
  const { h, fullName, fmtChicago } = window.TA_UI;
  const B = window.TA_BELTS, S = window.TA_STORE, PG = window.TA_PROGRAM;

  function beltChip(beltText) {
    const info = B.beltInfo(beltText);
    const swatch = h('span.belt-swatch');
    if (info.known) {
      const b = info.belt;
      swatch.style.background = b.split ? `linear-gradient(90deg, ${b.base} 50%, ${b.split} 50%)` : b.base;
      b.stripes.forEach((c, i) => swatch.append(h('i', { style: `background:${c};right:${6 + i * 6}px` + (c === b.base ? ';box-shadow:0 0 0 1.5px #fff' : '') })));   // a black tip on a black belt gets a white edge
    }
    if (info.known && info.belt.none) swatch.classList.add('none');
    return h('span.belt' + (info.known ? '' : '.unknown'), { title: info.known ? beltText : PG.RANK_CAP + ' not recognised: ' + (beltText || '(blank)') }, swatch,
      h('span.belt-name', beltText || 'No ' + PG.RANK), info.known ? null : h('span.flag', '?'));
  }

  const GRADES = [
    ['grade_forms', PG.GRADE_LABELS[0]], ['grade_defense', PG.GRADE_LABELS[1]], ['grade_sparring', PG.GRADE_LABELS[2]], ['grade_breaking', PG.GRADE_LABELS[3]],
  ];   // labels per program (Kumdo: Form, Gyukkum/Partner Defenses, Sparring, Dynamic Cut)

  // One row of A / B / C buttons per area. Tap a letter to set it, tap it again to clear. Saves at once.
  function gradeRows(studentId, onChange) {
    const wrap = h('div.grades'), locked = S.readOnly();
    const draw = () => {
      const p = S.progressOf(studentId);
      wrap.replaceChildren(...GRADES.map(([field, label]) =>
        h('div.grade-row', h('span.grade-label', label),
          h('div.grade-btns', ['A', 'B', 'C'].map((g) => h('button.gbtn.g' + g + (p[field] === g ? '.on' : ''), {
            type: 'button', disabled: locked, 'aria-pressed': p[field] === g ? 'true' : 'false', 'aria-label': `${label} ${g}`,
            onclick: () => { S.setProgress(studentId, { [field]: p[field] === g ? null : g }); draw(); if (onChange) onChange(); },
          }, g))))));
    };
    draw(); return wrap;
  }

  // Read-only grade pills (Instructor Review).
  function gradePills(p) {
    return h('div.pills', GRADES.map(([field, label]) => {
      const g = p[field];
      return h('span.pill' + (g ? '.g' + g : '.none'), h('b', label), ' ', g || '—');
    }));
  }

  // Testing time control: a dropdown on every student (row, board block, details sheet). Changing it saves at once.
  // Archived day / viewer: shows the time as plain text. onChange(newKey) runs after the change (to redraw).
  function timeControl(s, onChange) {
    const cur = S.slotOf(s);
    if (S.readOnly()) return h('span.time-chip', B.slotLabel(cur));
    const sel = h('select.time-select', { 'aria-label': 'Testing time for ' + fullName(s), title: 'Change testing time' },
      cur ? null : h('option', { value: '', selected: true }, 'No time'),
      B.SLOTS.map((x) => h('option', { value: x.key, selected: x.key === cur }, x.label)));
    sel.addEventListener('change', () => { if (!sel.value) return; S.setSlot([s.id], sel.value); if (onChange) onChange(sel.value); });
    return sel;
  }
  const timeChanged = (s) => S.progressOf(s.id).slot_override && S.progressOf(s.id).slot_override !== s.slot;

  // ---- belt: chip for the belt in use (a correction made in the app wins) + a subtle "edited" mark ----
  function studentBelt(s) {
    const p = S.progressOf(s.id), edited = p.belt_override && p.belt_override !== s.belt;
    return h('span.belt-wrap', beltChip(S.beltOf(s)), edited ? h('span.edited-tag', { title: PG.RANK_CAP + ' changed in the app. Signed up as: ' + (s.belt || '(blank)') }, 'edited') : null);
  }
  // Belt dropdown (details). onChange runs after a change (to redraw). Archived day / viewer: nothing.
  function beltControl(s, onChange) {
    if (S.readOnly()) return null;
    const cur = S.beltOf(s);
    const sel = h('select.belt-select', { 'aria-label': 'Current ' + PG.RANK + ' for ' + fullName(s), title: 'Change ' + PG.RANK },
      B.BELTS.some((b) => b.name === cur) ? null : h('option', { value: cur, selected: true }, (cur || '(blank)') + ' (not on the list)'),
      B.BELTS.map((b) => h('option', { value: b.name, selected: b.name === cur }, b.name + (b.name === s.belt && cur !== s.belt ? ' (signed up)' : ''))));
    sel.addEventListener('change', () => { S.setBelt(s.id, sel.value); if (onChange) onChange(sel.value); });
    return h('label.belt-edit', h('span.time-label', PG.RANK_CAP), sel);
  }

  // ---- "Fee ran/received" checkbox: owner + head instructors; the server records who and when ----
  const feeByText = (p) => (p.fee_done && p.fee_by_name ? `by ${p.fee_by_name.split(/[\s@]/)[0]}, ${fmtChicago(p.fee_at, { year: undefined })}` : '');
  function feeBox(s, compact) {
    const p = S.progressOf(s.id), by = feeByText(p);
    const cb = h('input.fee-check', { type: 'checkbox', checked: !!p.fee_done, disabled: S.readOnly(), 'aria-label': 'Fee ran/received for ' + fullName(s),
      onchange: (e) => { S.setFee(s.id, e.target.checked); const l = e.target.closest('.fee'); l.classList.toggle('on', e.target.checked); const b = l.querySelector('.fee-by'); if (b) b.textContent = ''; l.title = 'Fee ran/received'; } });
    return h('label.fee' + (p.fee_done ? '.on' : '') + (compact ? '.compact' : ''), { title: by ? 'Fee ran/received ' + by : 'Fee ran/received', dataset: { feeFor: s.id } }, cb,
      h('span.fee-text', compact ? 'Fee' : 'Fee ran/received'), compact ? null : h('span.fee-by', by));
  }
  // after the server confirms a fee change, fill in "by X, time" wherever that student's box is on screen
  S.listeners.add((what) => {
    if (what !== 'fee') return;
    document.querySelectorAll('label.fee[data-fee-for]').forEach((l) => {
      const by = feeByText(S.progressOf(l.dataset.feeFor)); l.title = by ? 'Fee ran/received ' + by : 'Fee ran/received';
      const b = l.querySelector('.fee-by'); if (b) b.textContent = by;
    });
  });

  // ---- "Showed" checkbox directly under the student's name (rows, board blocks, details sheet). Saves at once. ----
  // Every copy of the same student's box on screen stays in step. pointerdown is stopped so it never starts a board drag.
  function showedBox(s, onChange) {
    const p = S.progressOf(s.id);
    const cb = h('input.showed-check', { type: 'checkbox', checked: !!p.showed, disabled: S.readOnly(), 'aria-label': 'Showed: ' + fullName(s),
      onchange: (e) => { const on = e.target.checked; S.setShowed(s.id, on);
        document.querySelectorAll(`label.showed[data-showed-for="${s.id}"]`).forEach((l) => { l.classList.toggle('on', on); const i = l.querySelector('input'); if (i) i.checked = on; }); if (onChange) onChange(on); } });
    return h('label.showed' + (p.showed ? '.on' : ''), { title: 'Showed', dataset: { showedFor: s.id }, onpointerdown: (e) => e.stopPropagation(), onclick: (e) => e.stopPropagation() },
      cb, h('span.showed-text', 'Showed'));
  }
  // Read-only version (Instructor Review / print)
  const showedLine = (p) => h('span.showed-line' + (p.showed ? '.on' : ''), p.showed ? '✓ Showed' : '☐ Not marked showed');

  // small tag for students added by hand (no sign-up)
  // + the student's own school in the shared Black Belt Level app
  const homeTag = (s) => (PG.SHARED && s && s.home_school ? h('span.home-tag.home-' + s.home_school.toLowerCase(), { title: 'Home school' }, s.home_school) : null);
  const manualTag = (s) => [homeTag(s), s && s.manual ? h('span.manual-tag', { title: 'Added manually: no testing application' }, 'Added manually') : null];
  // School filter (shared app only): '' = both schools. Kept for this browser tab.
  const homeFilter = { get: () => { try { return sessionStorage.getItem('ta-home-filter') || ''; } catch (e) { return ''; } },
    set: (v) => { try { sessionStorage.setItem('ta-home-filter', v || ''); } catch (e) {} } };
  const homeOk = (s) => !PG.SHARED || !homeFilter.get() || s.home_school === homeFilter.get();
  function homeFilterSelect(onChange) {
    if (!PG.SHARED) return null;
    return h('select#home-filter.home-filter', { 'aria-label': 'School', onchange: (e) => { homeFilter.set(e.target.value); onChange(); } },
      [['', 'Both schools'], ...PG.HOME_SCHOOLS.map((x) => [x, x + ' only'])].map(([v, l]) => h('option', { value: v, selected: v === homeFilter.get() }, l)));
  }

  const ANSWERS = PG.ANSWERS;
  function answers(s) {
    return h('dl.answers', ANSWERS.map(([f, label]) => [h('dt', label), h('dd' + (s[f] ? '' : '.empty'), s[f] || 'No answer')]));
  }

  window.TA_PARTS = { homeTag, homeOk, homeFilter, homeFilterSelect, studentBelt, beltControl, feeBox, feeByText, showedBox, showedLine, timeControl, timeChanged, manualTag, beltChip, gradeRows, gradePills, answers, GRADES };
})();
