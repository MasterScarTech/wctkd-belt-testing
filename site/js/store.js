/*
 * Data layer: loads everything, keeps it in memory, and writes changes to Supabase.
 * Everything the owner adds (group, board position, grades, notes) goes to testing_progress through ONE path,
 * setProgress(), which updates the screen at once and keeps the change in a queue saved on this device until the
 * server confirms it. If the network drops, the queue retries by itself ("Offline · N waiting").
 * The CSV import is a separate server function (testing_import) that never touches testing_progress.
 */
(function () {
  const C = window.TA_CONFIG;
  const SCHOOL = window.TA_SCHOOL;   // every query below is scoped to this one school
  const sb = window.supabase.createClient(C.SUPABASE_URL, C.SUPABASE_ANON_KEY, {
    auth: { persistSession: true, autoRefreshToken: true, detectSessionInUrl: false, storageKey: 'wctkd-testing-auth-' + SCHOOL.toLowerCase() },
  });
  const OUTBOX_KEY = 'wctkd-testing-outbox-' + SCHOOL.toLowerCase();

  // days: all testing days of THIS school. day: the one on screen (the active one, or an archived one being viewed). canEdit: full-use user.
  const state = { days: [], day: null, canEdit: false, students: [], groups: [], progress: new Map(), lastImport: null, imports: [], loaded: false };
  const VIEW_KEY = 'wctkd-testing-viewday-' + SCHOOL.toLowerCase();
  let viewDayId = null; try { viewDayId = sessionStorage.getItem(VIEW_KEY) || null; } catch (e) { viewDayId = null; }
  // Read-only = archived day on screen, or a user without edit rights, or no day at all. The database enforces the same rules.
  const readOnly = () => !state.canEdit || !state.day || state.day.status !== 'active';
  // Testing time shown everywhere: the quick change made in the app (progress.slot_override), else what the form said.
  const slotOf = (s) => (state.progress.get(s.id) || {}).slot_override || s.slot;
  // Belt shown/sorted everywhere: the correction made in the app (progress.belt_override), else what the form said.
  const beltOf = (s) => (state.progress.get(s.id) || {}).belt_override || s.belt;
  const listeners = new Set();
  const emit = (what) => listeners.forEach((fn) => fn(what));
  const sync = { status: 'saved', waiting: 0 };   // saved | saving | offline | problem

  const PROGRESS_FIELDS = ['slot_override', 'belt_override', 'fee_done', 'showed', 'group_id', 'board_x', 'board_y', 'grade_forms', 'grade_defense', 'grade_sparring', 'grade_breaking', 'notes'];
  const blankProgress = (id) => ({ student_id: id, slot_override: null, belt_override: null, fee_done: false, fee_by_name: '', fee_at: null, showed: false, group_id: null, board_x: null, board_y: null, grade_forms: null, grade_defense: null, grade_sparring: null, grade_breaking: null, notes: '' });
  const progressOf = (id) => state.progress.get(id) || blankProgress(id);

  // ---------- outbox ----------
  let outbox = {};        // student_id -> { fields, v }
  try { outbox = JSON.parse(localStorage.getItem(OUTBOX_KEY) || '{}'); } catch (e) { outbox = {}; }
  const saveOutbox = () => { try { localStorage.setItem(OUTBOX_KEY, JSON.stringify(outbox)); } catch (e) { /* storage full or blocked: still works while the tab is open */ } };
  let flushPromise = null, retryTimer = null, version = 0;

  function setSync(status) { sync.status = status; sync.waiting = Object.keys(outbox).length; emit('sync'); }

  // One flush at a time; callers (e.g. load) can await the one already running.
  function flush() {
    if (!flushPromise) flushPromise = doFlush().finally(() => { flushPromise = null; });
    return flushPromise;
  }
  async function doFlush() {
    try {
      for (const id of Object.keys(outbox)) {
        const op = outbox[id]; if (!op) continue;
        const sentV = op.v, sentFields = Object.assign({}, op.fields);   // snapshot: more taps may merge into op while we wait
        setSync('saving');
        const { data: saved, error } = await sb.from('testing_progress').upsert(Object.assign({ student_id: id }, sentFields), { onConflict: 'student_id' }).select('student_id, fee_done, fee_by_name, fee_at');
        if (error) {
          const net = !error.code && /fetch|network|failed|load/i.test(error.message || '');
          if (net || (error.code || '').startsWith('08') || /JWT|expired/i.test(error.message || '')) {
            setSync('offline'); clearTimeout(retryTimer); retryTimer = setTimeout(flush, 5000); return;
          }
          delete outbox[id]; saveOutbox(); setSync('problem');
          window.TA_UI.toast('A change was refused by the server: ' + error.message, 'bad');
          setTimeout(() => load().catch(() => {}), 0); return;   // (not awaited: load() waits for this flush)
        }
        // the server records who changed the fee box and when: show it
        if (saved && saved[0] && 'fee_done' in sentFields) { const cur = state.progress.get(id); if (cur && cur.fee_done === saved[0].fee_done) { cur.fee_by_name = saved[0].fee_by_name; cur.fee_at = saved[0].fee_at; emit('fee'); } }
        if (outbox[id] && outbox[id].v === sentV) delete outbox[id];   // unchanged since we sent it
        // else: edited again while saving; it stays queued (with all its fields) and goes out on the next pass
        saveOutbox();
      }
      if (Object.keys(outbox).length) return doFlush();   // something was added while we were sending
      setSync('saved');
    } catch (e) {
      setSync('offline'); clearTimeout(retryTimer); retryTimer = setTimeout(flush, 5000);
    }
  }

  // fields: any of PROGRESS_FIELDS. Applies locally now, saves in the background.
  function setProgress(studentId, fields) {
    if (readOnly()) return;   // archived testing day (or viewer): nothing is saved
    const cur = Object.assign(blankProgress(studentId), state.progress.get(studentId) || {}, fields);
    state.progress.set(studentId, cur);
    const o = outbox[studentId] || { fields: {}, v: 0 };
    o.fields = Object.assign(o.fields, fields); o.v = ++version; outbox[studentId] = o;
    saveOutbox(); setSync('saving'); flush(); emit('progress');
  }
  const pending = () => Object.keys(outbox).length;

  // ---------- loading ----------
  async function selectAll(table, order, dayId) {
    const out = []; const size = 1000;
    for (let from = 0; ; from += size) {
      let q = sb.from(table).select('*').eq('school', SCHOOL).eq('day_id', dayId).range(from, from + size - 1);
      if (order) q = q.order(order);
      const { data, error } = await q; if (error) throw error;
      out.push(...data); if (data.length < size) break;
    }
    return out;
  }
  async function load() {
    if (pending()) { await flush(); }
    const [days, ok] = await Promise.all([
      sb.from('testing_days').select('*').eq('school', SCHOOL).order('created_at', { ascending: false }).then((r) => { if (r.error) throw r.error; return r.data; }),
      sb.rpc('testing_school_ok', { p_school: SCHOOL }).then((r) => { if (r.error) throw r.error; return r.data === true; }),
    ]);
    const day = days.find((d) => d.id === viewDayId) || days.find((d) => d.status === 'active') || null;
    if (day && day.status === 'active') setViewDay(null, true);   // viewing the active day = the default
    if (!day) {
      state.days = days; state.canEdit = ok; state.day = null;
      state.students = []; state.groups = []; state.imports = []; state.lastImport = null; state.progress = new Map();
      state.loaded = true; emit('load'); return;
    }
    const [students, groups, progress, imports] = await Promise.all([
      selectAll('testing_students', 'id', day.id), selectAll('testing_groups', 'created_at', day.id), selectAll('testing_progress', 'student_id', day.id),
      sb.from('testing_imports').select('*').eq('school', SCHOOL).eq('day_id', day.id).order('imported_at', { ascending: false }).limit(10).then((r) => { if (r.error) throw r.error; return r.data; }),
    ]);
    state.days = days; state.canEdit = ok; state.day = day;   // everything switches together
    state.students = students; state.groups = groups; state.imports = imports; state.lastImport = imports[0] || null;
    state.progress = new Map(progress.map((p) => [p.student_id, p]));
    // keep anything still waiting to be saved on top of what the server sent
    for (const [id, op] of Object.entries(outbox)) if (state.students.some((s) => s.id === id)) state.progress.set(id, Object.assign(blankProgress(id), state.progress.get(id) || {}, op.fields));
    state.loaded = true; emit('load');
  }
  function setViewDay(id, quiet) {
    viewDayId = id || null; try { id ? sessionStorage.setItem(VIEW_KEY, id) : sessionStorage.removeItem(VIEW_KEY); } catch (e) { /* ignore */ }
    if (!quiet) return load();
  }
  // Open an archived day (read-only) or go back to the active one (id = null).
  const viewDay = (id) => setViewDay(id);

  // ---------- testing days ----------
  async function newDay(name, date, archiveCurrent) {
    if (pending()) await flush();   // finish saving the current day's changes first
    const { data, error } = await sb.rpc('testing_new_day', { p_school: SCHOOL, p_name: name, p_date: date || null, p_archive_current: !!archiveCurrent });
    if (error) throw new Error(error.message);
    setViewDay(null, true); await load(); return data;
  }
  async function archiveDay(id) {
    if (pending()) await flush();   // nothing may still be waiting when the day turns read-only
    const { error } = await sb.rpc('testing_archive_day', { p_day: id });
    if (error) throw new Error(error.message);
    setViewDay(null, true); await load();
  }

  // ---------- groups ----------
  async function createGroup(name, slot) {
    if (readOnly()) throw new Error('This testing day is read-only');
    name = name.trim(); if (!name) throw new Error('Give the group a name');
    const { data, error } = await sb.from('testing_groups').insert({ school: SCHOOL, day_id: state.day.id, name, slot: slot || '' }).select().single();
    if (error) throw new Error(error.code === '23505' ? 'A group with that name already exists' : error.message);
    state.groups.push(data); emit('groups'); return data;
  }
  async function renameGroup(id, name) {
    name = name.trim(); if (!name) throw new Error('Give the group a name');
    const { data, error } = await sb.from('testing_groups').update({ name }).eq('id', id).select().single();
    if (error) throw new Error(error.code === '23505' ? 'A group with that name already exists' : error.message);
    Object.assign(state.groups.find((g) => g.id === id), data); emit('groups');
  }
  async function deleteGroup(id) {
    const { error } = await sb.from('testing_groups').delete().eq('id', id);
    if (error) throw new Error(error.message);
    state.groups = state.groups.filter((g) => g.id !== id);
    for (const p of state.progress.values()) if (p.group_id === id) { p.group_id = null; p.board_x = null; p.board_y = null; }
    emit('groups');
  }
  // Put students in a group (or null = remove). Board position resets so they appear in the next free spot.
  // Change the testing time of one or more students (any student, not only manual ones). Saved on their progress row, so a later
  // CSV import never undoes it. Choosing the time they signed up for clears the change.
  function setSlot(studentIds, key) {
    studentIds.forEach((id) => { const s = state.students.find((x) => x.id === id); if (s) setProgress(id, { slot_override: key === s.slot ? null : key }); });
    emit('slots');   // tab counts
  }
  // Correct a student's belt (any student). Saved on their progress row so a CSV import never reverts it. Picking the belt they signed up with clears it.
  function setBelt(studentId, belt) {
    const s = state.students.find((x) => x.id === studentId); if (!s) return;
    setProgress(studentId, { belt_override: !belt || belt === s.belt ? null : belt });
  }
  const setFee = (studentId, done) => setProgress(studentId, { fee_done: !!done });
  // "Showed" box under the name: on the progress row, so imports never overwrite or clear it
  const setShowed = (studentId, on) => setProgress(studentId, { showed: !!on });
  function assignGroup(studentIds, groupId) {
    studentIds.forEach((id) => setProgress(id, { group_id: groupId, board_x: null, board_y: null }));
  }

  // ---------- students added by hand (owner only; server functions check it) ----------
  // fields: first, last, belt, age, belt_size, slot, email, phone, fee. notes (optional) goes to the student's progress notes.
  async function saveStudent(id, fields, notes) {
    const { data, error } = await sb.rpc('testing_save_student', { p_school: SCHOOL, p_day: state.day.id, p_id: id || null, p: fields });
    if (error) throw new Error(error.message);
    if (!id && notes && notes.trim()) setProgress(data.id, { notes: notes.trim() });
    await load(); return data;
  }
  async function deleteStudent(id) {
    const { error } = await sb.rpc('testing_delete_student', { p_id: id });
    if (error) throw new Error(error.message);
    state.progress.delete(id); delete outbox[id]; saveOutbox();
    await load();
  }

  // ---------- import ----------
  async function importRows(rows, fileName) {
    const { data, error } = await sb.rpc('testing_import', { p_school: SCHOOL, p_day: state.day.id, p_rows: rows, p_file: fileName || '' });
    if (error) throw new Error(error.message);
    await load(); return data;
  }

  // refresh when the tab comes back, unless a change is still waiting to save
  let lastLoad = Date.now();
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState !== 'visible' || !state.loaded || pending()) return;
    const a = document.activeElement; if (a && /^(TEXTAREA|INPUT|SELECT)$/.test(a.tagName)) return;
    if (Date.now() - lastLoad > 20000) { lastLoad = Date.now(); load().catch(() => {}); }
  });
  window.addEventListener('online', () => { if (pending()) flush(); });
  if (pending()) setTimeout(flush, 500);

  window.TA_STORE = { sb, SCHOOL, state, sync, listeners, progressOf, slotOf, beltOf, setBelt, setFee, setShowed, readOnly, setSlot, newDay, archiveDay, viewDay, setProgress, pending, load, flush, createGroup, renameGroup, deleteGroup, assignGroup, importRows, saveStudent, deleteStudent, PROGRESS_FIELDS,
    clearLocal() { outbox = {}; saveOutbox(); try { sessionStorage.removeItem(VIEW_KEY); } catch (e) {} state.days = []; state.day = null; state.students = []; state.groups = []; state.progress = new Map(); state.loaded = false; } };
})();
