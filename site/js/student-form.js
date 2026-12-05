/*
 * "Add student" / "Edit student" form (owner only) for students who did not submit a testing application.
 * TA_FORM.open({ student, slot, onSaved }) : student = null to add, or a manual student to edit/delete.
 * Saving goes through the server functions testing_save_student / testing_delete_student.
 */
(function () {
  const { h, toast } = window.TA_UI;
  const B = window.TA_BELTS, S = window.TA_STORE;
  const PAYMENTS = ['Charge my card on file', 'Send me an invoice to pay online', 'Check or cash at the school'];

  function open(opts) {
    const st = opts.student || null;
    const overlay = h('div.sheet-overlay'), box = h('div.sheet', { role: 'dialog', 'aria-modal': 'true', 'aria-label': st ? 'Edit student' : 'Add student' });
    overlay.append(box); document.body.append(overlay); document.body.classList.add('noscroll');
    const close = () => { overlay.remove(); document.body.classList.remove('noscroll'); document.removeEventListener('keydown', onKey); };
    const onKey = (e) => { if (e.key === 'Escape') close(); };
    document.addEventListener('keydown', onKey);
    overlay.addEventListener('pointerdown', (e) => { if (e.target === overlay) close(); });

    const f = (id, label, node, hint) => h('label.field', { for: id }, h('span', label, hint ? h('em', ' ' + hint) : null), node);
    const first = h('input#sf-first', { type: 'text', value: st ? st.first_name : '', required: true, autocomplete: 'off', maxlength: 60 });
    const last = h('input#sf-last', { type: 'text', value: st ? st.last_name : '', required: true, autocomplete: 'off', maxlength: 60 });
    const belt = h('select#sf-belt', B.BELTS.map((b) => h('option', { value: b.name, selected: st ? st.belt === b.name : false }, b.name)));
    if (st && st.belt && !B.BELTS.some((b) => b.name === st.belt)) belt.prepend(h('option', { value: st.belt, selected: true }, st.belt + ' (not on the list)'));
    const age = h('input#sf-age', { type: 'number', min: 1, max: 99, inputmode: 'numeric', value: st && st.age != null ? st.age : '' });
    const size = h('input#sf-size', { type: 'text', inputmode: 'numeric', maxlength: 4, value: st ? st.belt_size : '' });
    const slot = h('select#sf-slot', B.SLOTS.map((s) => h('option', { value: s.key, selected: s.key === (st ? S.slotOf(st) : opts.slot) }, s.label)));
    const SH = window.TA_PROGRAM.SHARED;   // shared Black Belt Level app: the student's school is required
    const home = SH ? h('select#sf-home', { required: true }, h('option', { value: '' }, 'Choose…'), window.TA_PROGRAM.HOME_SCHOOLS.map((x) => h('option', { value: x, selected: st ? st.home_school === x : false }, x))) : null;
    const email = h('input#sf-email', { type: 'email', value: st ? st.email : '', autocomplete: 'off', inputmode: 'email' });
    const phone = h('input#sf-phone', { type: 'tel', value: st ? st.phone : '', autocomplete: 'off' });
    const payOpts = [...PAYMENTS]; if (st && st.fee_method && !payOpts.includes(st.fee_method)) payOpts.push(st.fee_method);
    const pay = h('select#sf-pay', h('option', { value: '' }, '—'), payOpts.map((p) => h('option', { value: p, selected: st ? st.fee_method === p : false }, p)));
    const notes = st ? null : h('textarea#sf-notes', { rows: 3, placeholder: 'Optional notes about this student' });
    const err = h('p.error', { role: 'alert' });
    const save = h('button#sf-save.btn.primary', { type: 'submit' }, st ? 'Save changes' : 'Add student');

    const form = h('form.studentform', {
      onsubmit: async (e) => {
        e.preventDefault(); err.textContent = ''; save.disabled = true;
        try {
          if (SH && !home.value) throw new Error('Choose the student’s school (Inverness or Hoover).');
          const row = await S.saveStudent(st ? st.id : null, { first: first.value, last: last.value, belt: belt.value, age: age.value, belt_size: size.value,
            slot: window.TA_PROGRAM.ONE_TIME ? '' : slot.value, email: email.value, phone: phone.value, fee: pay.value, home_school: SH ? home.value : undefined }, notes ? notes.value : '');
          close(); toast(st ? 'Saved' : `${row.first_name} ${row.last_name} added`); if (opts.onSaved) opts.onSaved(row);
        } catch (ex) { err.textContent = ex.message; save.disabled = false; }
      },
    },
    h('div.sheet-head', h('h2', st ? 'Edit student' : 'Add student'), h('button.btn.icon', { type: 'button', 'aria-label': 'Close', onclick: close }, '✕')),
    h('p.muted.small', st ? 'Added by hand, so you can change or delete this student.' : 'For a student who did not submit a testing application. A later CSV with the same name will merge into this record.'),
    h('div.fields',
      f('sf-first', 'First name *', first), f('sf-last', 'Last name *', last), SH ? f('sf-home', 'School *', home) : null,
      f('sf-belt', 'Current ' + window.TA_PROGRAM.RANK, belt), window.TA_PROGRAM.ONE_TIME ? null : f('sf-slot', 'Testing time', slot),
      f('sf-age', 'Age', age), (window.TA_PROGRAM.ONE_TIME || window.TA_PROGRAM.BBL) ? null : f('sf-size', 'Belt size', size),
      f('sf-email', 'Email', email, '(optional)'), f('sf-phone', 'Phone', phone, '(optional)'),
      f('sf-pay', 'Payment method', pay), notes ? f('sf-notes', 'Notes', notes) : null),
    err,
    h('div.sheet-nav', st ? h('button#sf-delete.btn.danger', { type: 'button', onclick: async () => {
        if (!window.confirm(`Delete ${st.first_name} ${st.last_name}? Their grades, notes and group spot are deleted too. This cannot be undone.`)) return;
        try { await S.deleteStudent(st.id); close(); toast('Student deleted'); if (opts.onSaved) opts.onSaved(null); } catch (ex) { err.textContent = ex.message; }
      } }, 'Delete student') : h('span'), h('div.row-btns', h('button.btn', { type: 'button', onclick: close }, 'Cancel'), save)));
    box.append(form); first.focus();
  }

  window.TA_FORM = { open };
})();
