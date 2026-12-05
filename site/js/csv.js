/*
 * CSV reading for the sign-up export. No library: a small RFC 4180 parser plus the column mapping.
 * Column headers are matched by their first words (ignoring case, spaces, colons), so "Student First Name:"
 * and "Student First Name" both work and a renamed tail does not break the import.
 */
(function () {
  function parse(text) {
    text = String(text).replace(/^\uFEFF/, '');
    const rows = []; let row = [], cur = '', q = false;
    for (let i = 0; i < text.length; i++) {
      const c = text[i];
      if (q) {
        if (c === '"') { if (text[i + 1] === '"') { cur += '"'; i++; } else q = false; } else cur += c;
      } else if (c === '"') q = true;
      else if (c === ',') { row.push(cur); cur = ''; }
      else if (c === '\n' || c === '\r') { if (c === '\r' && text[i + 1] === '\n') i++; row.push(cur); cur = ''; rows.push(row); row = []; }
      else cur += c;
    }
    if (cur !== '' || row.length) { row.push(cur); rows.push(row); }
    return rows.filter((r) => r.some((v) => v.trim() !== ''));
  }

  const squash = (s) => String(s || '').toLowerCase().replace(/[^a-z0-9]/g, '');
  // field -> header prefix (squashed). Order matters: 'currentbeltsize' is tested before 'currentbelt'.
  // The column list lives in program.js (the Tae Kwon Do and Kumdo sign-up forms differ).
  const PG = window.TA_PROGRAM, COLUMNS = PG.CSV_COLUMNS, REQUIRED = PG.CSV_REQUIRED;

  // "11/11/2026 11:01 AM" -> "2026-11-11T11:01:00" (wall clock as written; no time zone conversion)
  function isoDate(s) {
    const m = String(s || '').trim().match(/^(\d{1,2})\/(\d{1,2})\/(\d{4})(?:\s+(\d{1,2}):(\d{2})(?::\d{2})?\s*(AM|PM)?)?$/i);
    if (!m) return null;
    let h = m[4] ? parseInt(m[4], 10) : 0; const ap = (m[6] || '').toUpperCase();
    if (ap === 'PM' && h < 12) h += 12; if (ap === 'AM' && h === 12) h = 0;
    const p = (n) => String(n).padStart(2, '0');
    return `${m[3]}-${p(m[1])}-${p(m[2])}T${p(h)}:${m[5] || '00'}:00`;
  }

  // Returns { rows: [...import objects], problems: [...], missing: [...] }
  function readSignups(text) {
    const grid = parse(text);
    if (grid.length < 2) return { rows: [], missing: ['(the file has no data rows)'], problems: [] };
    const heads = grid[0].map(squash), idx = {};
    for (const [field, prefix] of COLUMNS) {   // prefix: one header prefix or a list (first match wins, in list order)
      const list = Array.isArray(prefix) ? prefix : [prefix];
      idx[field] = -1;
      for (const pre of list) {
        const i = field === 'belt' ? heads.findIndex((h) => h.startsWith(pre) && !h.startsWith('currentbeltsize')) : heads.findIndex((h) => h.startsWith(pre));
        if (i >= 0) { idx[field] = i; break; }
      }
    }
    // shared Black Belt app: which school's export this is (from a header only that form has)
    const hint = (PG.CSV_HOME_HINTS || []).find(([pre]) => heads.some((h) => h.startsWith(pre)));
    const home = hint ? hint[1] : '';
    const missing = REQUIRED.filter((f) => idx[f] < 0);
    if (missing.length) return { rows: [], missing, problems: [], home };
    const get = (r, f) => (idx[f] >= 0 && r[idx[f]] != null ? String(r[idx[f]]).replace(/\s+/g, ' ').trim() : '');
    const rows = [], problems = [];
    grid.slice(1).forEach((r, i) => {
      const ageRaw = get(r, 'age'), age = /^\d{1,3}$/.test(ageRaw) ? parseInt(ageRaw, 10) : null;
      const groupText = PG.ONE_TIME ? '' : get(r, 'group'), slot = PG.ONE_TIME ? '' : window.TA_BELTS.slotFromForm(groupText);
      const done = get(r, 'completed');
      const row = {
        first: get(r, 'first'), last: get(r, 'last'), email: get(r, 'email'), phone: get(r, 'phone'),
        belt: get(r, 'belt'), belt_size: get(r, 'belt_size'), age, fee: get(r, 'fee'),
        enjoy: get(r, 'enjoy'), challenge: get(r, 'challenge'), goal: get(r, 'goal'), parent: get(r, 'parent'),
        slot, slot_raw: groupText, completed_on: isoDate(done),
      };
      if (!row.first && !row.last) { problems.push(`Row ${i + 2}: no name, skipped`); return; }
      if (PG.CANON_RANK) { const info = window.TA_BELTS.beltInfo(row.belt); if (info.known) row.belt = info.belt.name; }   // tidy to the official level label
      if (!slot && PG.BBL) problems.push(`Row ${i + 2} (${row.first} ${row.last}): no testing time (${groupText ? 'unable to attend' : 'blank'}); listed under “No time”`);
      else if (!slot && !PG.ONE_TIME) problems.push(`Row ${i + 2} (${row.first} ${row.last}): testing time not recognised`);
      if (!window.TA_BELTS.beltInfo(row.belt).known) problems.push(`Row ${i + 2} (${row.first} ${row.last}): unknown ${PG.RANK} "${row.belt}"`);
      rows.push(row);
    });
    return { rows, missing: [], problems, home };
  }

  // Same normalisation as the database (used only to preview duplicates before importing).
  const keyOf = (r) => (r.first + ' ' + r.last).toLowerCase().replace(/\s+/g, ' ').trim() + '|' + r.email.toLowerCase().trim();

  window.TA_CSV = { parse, readSignups, isoDate, keyOf };
})();
