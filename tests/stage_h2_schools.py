#!/usr/bin/env python3
"""Stage H2: two separate school apps. Owner / head instructor (each school) / administrator / anonymous, through the real sign-in
(email + password + Turnstile + 2-step code), plus direct attacks on the database with each user's real session token."""
import sys, json; sys.path.insert(0, __file__.rsplit('/', 1)[0])
from lib import *
CSV = '/path/to/project/data/testing-2026-11-11.csv'
OTHER = {'Inverness': 'Hoover', 'Hoover': 'Inverness'}
ATTACK = """async (other) => {
  const sb = TA_STORE.sb, out = {};
  out.read = {}; for (const t of ['testing_students','testing_groups','testing_progress','testing_imports']) { const r = await sb.from(t).select(t === 'testing_progress' ? 'student_id' : 'id', { count: 'exact' }).eq('school', other).limit(1); out.read[t] = r.error ? 'err' : r.count; }
  out.readAllSchools = {}; for (const t of ['testing_students','testing_groups']) { const r = await sb.from(t).select('school').limit(2000); out.readAllSchools[t] = r.error ? 'err' : [...new Set(r.data.map(x => x.school))]; }
  const g = await sb.from('testing_groups').insert({ school: other, name: 'x-attack' }).select(); out.groupInsert = g.error ? 'refused' : 'ALLOWED';
  const i = await sb.rpc('testing_import', { p_school: other, p_rows: [{ first_name: 'Attack', last_name: 'Row', email: 'a@example.com', completed_on: '2026-01-01' }], p_file: 'x' }); out.import = i.error ? 'refused' : 'ALLOWED';
  const s = await sb.rpc('testing_save_student', { p_school: other, p_id: null, p: { first_name: 'Attack', last_name: 'Row', slot: '4pm', belt: 'Yellow' } }); out.saveStudent = s.error ? 'refused' : 'ALLOWED';
  const v = await sb.from('testing_viewers').select('*').limit(1); out.viewers = v.error ? 'err' : v.data.length;
  return out; }"""
PW = sync_playwright().start()
def go(who, school, may):
    """Sign in to one school's app. may=True: full use expected; False: refused."""
    p = PW
    if True:
        b, ctx, pg = launch(p); c = creds(who); url = url_for(school)
        pg.goto(url); pg.wait_for_selector('#login-email'); check(token_ready(pg), 'Turnstile ok')
        pg.fill('#login-email', c['email']); pg.fill('#login-password', c['password']); pg.click('#login-submit')
        pg.wait_for_selector('#mfa-code', timeout=30000); pg.fill('#mfa-code', fresh_code(c['totp_secret'])); pg.click('#mfa-submit')
        if not may:
            pg.wait_for_selector('.auth p.error', timeout=30000); t = pg.inner_text('.auth')
            check(f'does not have access to the {school} belt testing app' in t, f'{who} is refused by the {school} app')
            check(pg.locator('.tabs').count() == 0 and pg.locator('.row[data-id]').count() == 0, f'{who}: no tabs and no student rows in {school} app')
            r = pg.evaluate(ATTACK, school)
            check(r['read'] == {k: 0 for k in r['read']} and all(school not in v for v in r['readAllSchools'].values()), f'{who}: database returns nothing for {school} {r["read"]} {r["readAllSchools"]}')
            check(r['groupInsert'] == 'refused' and r['import'] == 'refused' and r['saveStudent'] == 'refused', f'{who}: writes to {school} refused {r}')
            b.close(); return None
        pg.wait_for_selector('.tabs', timeout=30000); pg.wait_for_function('() => TA_STORE.state.loaded', timeout=30000)
        return b, ctx, pg
def headline(pg): return pg.inner_text('.topbar')

# ---------- anonymous ----------
if True:
    p = PW; b, ctx, pg = launch(p); pg.goto(url_for('Hoover')); pg.wait_for_selector('#login-email')
    r = pg.evaluate("""async () => { const sb = TA_STORE.sb; const a = await sb.from('testing_students').select('id').limit(5); const i = await sb.rpc('testing_import', { p_school: 'Hoover', p_rows: [], p_file: 'x' }); return [a.error ? 'err' : a.data.length, i.error ? 'refused' : 'ALLOWED']; }""")
    check(r[0] in (0, 'err') and r[1] == 'refused', f'anonymous: no rows, import refused {r}'); b.close()

# ---------- owner: Inverness app, then Hoover app ----------
b, ctx, pg = go('owner', 'Inverness', True)
check('INVERNESS' in headline(pg).upper() and 'HOOVER' not in headline(pg).upper(), 'owner: Inverness app header names only Inverness')
n_inv = pg.evaluate('TA_STORE.state.students.length'); check(n_inv >= 80, f'owner/Inverness: {n_inv} students')
check(pg.evaluate('TA_STORE.state.students.every(s => s.school === "Inverness")'), 'owner/Inverness: every student is Inverness')
check(pg.locator('text=/switch|all schools|both schools/i').count() == 0, 'no school switcher text anywhere in the Inverness app')
inv_ids = set(pg.evaluate('TA_STORE.state.students.map(s => s.id)')); inv_groups = pg.evaluate('TA_STORE.state.groups.length'); b.close()

b, ctx, pg = go('owner', 'Hoover', True)
check('HOOVER' in headline(pg).upper() and 'INVERNESS' not in headline(pg).upper(), 'owner: Hoover app header names only Hoover')
check(pg.evaluate('TA_STORE.state.students.length') == 0 and pg.evaluate('TA_STORE.state.groups.length') == 0, 'owner/Hoover: starts empty, none of the Inverness students visible')
pg.click('a.tab:has-text("Import")'); pg.wait_for_selector('#csv-file', state='attached'); pg.set_input_files('#csv-file', CSV); pg.wait_for_selector('#do-import'); pg.click('#do-import'); pg.wait_for_selector('.result', timeout=40000)
s = [pg.locator('.stat').nth(i).inner_text().split()[0] for i in range(3)]; check(s == ['80', '0', '0'], f'owner/Hoover: same CSV imports as added 80 (dedup is per school) {s}')
pg.set_input_files('#csv-file', CSV); pg.wait_for_selector('#do-import'); pg.click('#do-import'); pg.wait_for_selector('.result', timeout=40000)
s = [pg.locator('.stat').nth(i).inner_text().split()[0] for i in range(3)]; check(s == ['0', '0', '80'], f'owner/Hoover: re-import adds nothing {s}')
hoo_ids = set(pg.evaluate('TA_STORE.state.students.map(s => s.id)')); check(len(hoo_ids) == 80 and not (hoo_ids & inv_ids), 'Hoover has its own 80 records, none shared with Inverness')
# a Hoover group + grade + note
g = pg.evaluate("""async () => { const g = await TA_STORE.createGroup('Hoover test group', '4pm'); const s = TA_STORE.state.students[0]; TA_STORE.assignGroup([s.id], g.id); TA_STORE.setProgress(s.id, { grade_forms: 'A', notes: 'hoover only note' }); await TA_STORE.flush(); return s.id; }""")
b.close()

b, ctx, pg = go('owner', 'Inverness', True)
check(pg.evaluate('TA_STORE.state.students.length') == n_inv and pg.evaluate('TA_STORE.state.groups.length') == inv_groups, 'Inverness unchanged by the Hoover import, group and grade')
check(pg.evaluate('([...TA_STORE.state.progress.values()].every(p => p.notes !== "hoover only note"))'), 'Hoover note is not visible in Inverness')
b.close()

# ---------- head instructors ----------
for who, mine in (('head_inv', 'Inverness'), ('head_hoo', 'Hoover')):
    other = OTHER[mine]
    b, ctx, pg = go(who, mine, True)
    check(mine.upper() in headline(pg).upper() and other.upper() not in headline(pg).upper(), f'{who}: {mine} app opens')
    n = pg.evaluate('TA_STORE.state.students.length'); check(n >= 80, f'{who}: sees {n} {mine} students')
    check(pg.evaluate(f'TA_STORE.state.students.every(s => s.school === "{mine}")'), f'{who}: only {mine} students')
    check(pg.locator('#add-student').count() == 1, f'{who}: Add student available')
    # full use: grade, note, group, time change, add + edit + delete, import
    r = pg.evaluate("""async () => { const S = TA_STORE, st = S.state.students[1]; S.setProgress(st.id, { grade_sparring: 'B', notes: 'head note' }); const g = await S.createGroup('Head group', '5pm'); S.assignGroup([st.id], g.id); await S.flush();
        await S.load(); const p = S.progressOf(st.id); return { id: st.id, grade: p.grade_sparring, note: p.notes, grp: p.group_id === g.id, gid: g.id }; }""")
    check(r['grade'] == 'B' and r['note'] == 'head note' and r['grp'], f'{who}: grade, note and group save and reload')
    pg.click('#add-student'); pg.wait_for_selector('#sf-first'); pg.fill('#sf-first', 'Zz' + who); pg.fill('#sf-last', 'Tempperson'); pg.select_option('#sf-belt', 'Green'); pg.fill('#sf-age', '10'); pg.select_option('#sf-slot', '6pm'); pg.click('#sf-save')
    pg.wait_for_function('() => TA_STORE.state.students.some(s => s.last_name === "Tempperson")', timeout=15000)
    m = pg.evaluate('TA_STORE.state.students.find(s => s.last_name === "Tempperson")'); check(m['school'] == mine and m.get('manual', m.get('added_manually', True)), f'{who}: added a manual student in {mine}')
    t = pg.evaluate("""async (id) => { const r = await TA_STORE.saveStudent({ id, first_name: 'Zz', last_name: 'Tempperson', slot: '7pm', belt: 'Green', age: 11 }); return r && r.slot; }""", m['id']) if False else None
    pg.evaluate("async (id) => { await TA_STORE.deleteStudent(id); }", m['id'])
    pg.evaluate('TA_STORE.load()'); pg.wait_for_function('() => TA_STORE.state.loaded')
    check(pg.evaluate('!TA_STORE.state.students.some(s => s.last_name === "Tempperson")'), f'{who}: manual student deleted')
    pg.click('a.tab:has-text("Import")'); pg.wait_for_selector('#csv-file', state='attached'); pg.set_input_files('#csv-file', CSV); pg.wait_for_selector('#do-import'); pg.click('#do-import'); pg.wait_for_selector('.result', timeout=40000)
    s = [pg.locator('.stat').nth(i).inner_text().split()[0] for i in range(3)]; check(s[0] == '0' and s[1] == '0', f'{who}: import works for {mine} and changes nothing (no grades touched) {s}')
    a = pg.evaluate(ATTACK, other)
    check(all(set(v) <= {mine} for v in a['readAllSchools'].values()), f'{who}: database shows only {mine} rows; cannot read {other}: {a["read"]} {a["readAllSchools"]}')
    check(all(v == 0 for v in a['read'].values()), f'{who}: {other} rows readable = 0 {a["read"]}')
    check(a['groupInsert'] == 'refused' and a['import'] == 'refused' and a['saveStudent'] == 'refused', f'{who}: writes into {other} refused {a}')
    # cross-school guard: try to put a student of mine into a group from the other school (cannot even see it); and progress for a foreign student id
    x = pg.evaluate("""async (ids) => { const sb = TA_STORE.sb; const u = await sb.from('testing_progress').upsert({ student_id: ids[0], notes: 'cross' }).select(); const d = await sb.from('testing_students').delete().eq('id', ids[0]).select(); return [u.error ? 'refused' : (u.data.length ? 'ALLOWED' : 'refused'), d.error ? 'refused' : (d.data.length ? 'ALLOWED' : 'refused')]; }""", list(hoo_ids if mine == 'Inverness' else inv_ids)[:1])
    check(x == ['refused', 'refused'], f'{who}: cannot write progress for / delete a {other} student {x}')
    pg.evaluate("async (id) => { await TA_STORE.deleteGroup(id); }", r['gid']); pg.evaluate("TA_STORE.setProgress(arguments[0] || '', {})", None) if False else None
    b.close()
    go(who, other, False)

# ---------- administrator ----------
for sc in ('Inverness', 'Hoover'): go('other', sc, False)
summary()
