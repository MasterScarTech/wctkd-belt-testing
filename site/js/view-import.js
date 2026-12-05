/* Import tab (owner): choose the new CSV, see a preview, import. Upserts; never creates duplicates. */
(function () {
  const { h, fmtChicago, toast } = window.TA_UI;
  const S = window.TA_STORE, CSV = window.TA_CSV;
  let pending = null;   // { name, parsed }
  let result = null;

  function summaryBox(r) {
    return h('div.result', h('h3', 'Import finished'),
      h('div.stats', stat(r.added, 'added'), stat(r.updated, 'updated'), stat(r.unchanged, 'unchanged')),
      h('p.muted', `${r.rows_in_file} rows in the file · ${r.unique_in_file} unique students` + (r.duplicates_in_file ? ` · ${r.duplicates_in_file} repeated sign-up${r.duplicates_in_file === 1 ? '' : 's'} merged (latest kept)` : '')),
      r.merged_manual ? h('p.muted', `${r.merged_manual} sign-up${r.merged_manual === 1 ? '' : 's'} merged into a student you added by hand (their time and grades were kept).`) : null,
      h('p.muted', 'Grades, notes, groups, board positions, fee checks, Showed checks and ' + window.TA_PROGRAM.RANK + ' changes were not touched.'));
  }
  const stat = (n, label) => h('div.stat', h('b', String(n)), h('span', label));

  function render(root) {
    const last = S.state.lastImport;
    const file = h('input#csv-file', { type: 'file', accept: '.csv,text/csv', onchange: async (e) => {
      const f = e.target.files[0]; if (!f) return; result = null;
      pending = { name: f.name, parsed: CSV.readSignups(await f.text()) }; render(root);
    } });
    let preview = null;
    if (pending) {
      const p = pending.parsed;
      if (p.missing.length) preview = h('p.error', 'This does not look like the sign-up export. Missing columns: ' + p.missing.join(', '));
      else {
        const keys = new Set(p.rows.map(CSV.keyOf)), existing = new Set(S.state.students.map((s) => s.student_key));
        const fresh = [...keys].filter((k) => !existing.has(k)).length;
        // shared Black Belt Level app: every file belongs to one school (auto-detected from its headers; can be changed)
        const SH = window.TA_PROGRAM.SHARED;
        if (SH && pending.home == null) pending.home = p.home || '';
        const homeSel = SH ? h('label.imp-home', h('span', 'These students are from: '), h('select#imp-home', { onchange: (e) => { pending.home = e.target.value; render(root); } },
          h('option', { value: '' }, 'Choose the school…'), window.TA_PROGRAM.HOME_SCHOOLS.map((x) => h('option', { value: x, selected: pending.home === x }, x + (p.home === x ? ' (detected from the file)' : ''))))) : null;
        preview = h('div.preview', homeSel,
          h('p', h('strong', pending.name), ` · ${p.rows.length} rows · ${keys.size} unique students (${p.rows.length - keys.size} repeated sign-up${p.rows.length - keys.size === 1 ? '' : 's'}) · about ${fresh} new`),
          p.problems.length ? h('details', h('summary.flagtext', `${p.problems.length} thing${p.problems.length === 1 ? '' : 's'} to look at`), h('ul', p.problems.map((x) => h('li', x)))) : null,
          h('button#do-import.btn.primary.big', { type: 'button', onclick: async (ev) => {
            if (SH && !pending.home) { toast('Choose the school (Inverness or Hoover) first', 'bad'); return; }
            ev.target.disabled = true; ev.target.textContent = 'Importing…';
            const rows = SH ? p.rows.map((r) => Object.assign({}, r, { home_school: pending.home })) : p.rows;
            try { result = await S.importRows(rows, pending.name); pending = null; window.TA_DEBUG.draw(); toast('Import finished'); }
            catch (err) { toast('Import failed: ' + err.message, 'bad'); render(root); }
          } }, 'Import this file'));
      }
    }
    const locked = S.readOnly();
    root.replaceChildren(h('section.import',
      h('div.page-head', h('h2', 'Import sign-ups'),
        h('p.muted', (S.state.day ? S.state.day.name + ' · ' : '') + (last ? `Last imported: ${fmtChicago(last.imported_at)}` : 'Nothing imported yet.'))),
      locked ? h('p.empty-state', 'This testing day is archived, so it is read-only. Imports go into the active testing day.') : [
      h('p', `Choose the newest CSV from the sign-up form. It goes into the testing day “${S.state.day.name}”: new students are added and existing ones are refreshed (${window.TA_PROGRAM.ONE_TIME ? 'sash, age, answers' : 'belt, age, time, answers'}). No one is duplicated within this testing day, and grades, notes, groups, ${window.TA_PROGRAM.ONE_TIME ? 'sash changes, fee checks, Showed checks' : 'time changes, belt changes, fee checks, Showed checks'} and positions are never touched. No one is ever deleted by an import.`),
      h('label.filepick', h('span.btn.primary', 'Choose CSV file…'), file)],
      locked ? null : preview, result ? summaryBox(result) : null,
      S.state.imports.length ? h('div.history', h('h3', 'Recent imports'),
        h('table', h('thead', h('tr', ['When', 'File', 'Rows', 'Added', 'Updated', 'Unchanged'].map((x) => h('th', x)))),
          h('tbody', S.state.imports.map((i) => h('tr', h('td', fmtChicago(i.imported_at)), h('td', i.file_name || '–'), h('td', i.rows_in_file), h('td', i.added), h('td', i.updated), h('td', i.unchanged)))))) : null));
  }
  window.TA_VIEWS = Object.assign(window.TA_VIEWS || {}, { import: render });
})();
