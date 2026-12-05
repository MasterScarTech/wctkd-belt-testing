#!/usr/bin/env python3
"""Stage I2: roles after removing 2-step from the testing apps, school separation with testing days, and the time control on the LIVE
Inverness day (read-only checks: nothing is written to Inverness)."""
import sys; sys.path.insert(0, __file__.rsplit('/', 1)[0])
from lib import *
CSV = '/path/to/project/data/testing-2026-11-11.csv'; OUT = '/path/to/project/screenshots/'
PW = sync_playwright().start()
ATTACK = """async (other) => { const sb = TA_STORE.sb, o = {};
  let r = await sb.from('testing_days').select('id', { count: 'exact' }).eq('school', other).limit(1); o.days = r.error ? 'err' : r.count;
  r = await sb.from('testing_students').select('id', { count: 'exact' }).eq('school', other).limit(1); o.students = r.error ? 'err' : r.count;
  r = await sb.rpc('testing_new_day', { p_school: other, p_name: 'attack day', p_date: null, p_archive_current: true }); o.newDay = r.error ? 'refused' : 'ALLOWED';
  const d = await sb.from('testing_days').select('id').eq('school', other).limit(1);
  const id = d.data && d.data[0] ? d.data[0].id : '00000000-0000-0000-0000-000000000000';
  r = await sb.rpc('testing_archive_day', { p_day: id }); o.archive = r.error ? 'refused' : 'ALLOWED';
  r = await sb.rpc('testing_import', { p_school: other, p_day: id, p_rows: [], p_file: 'x' }); o.import = r.error ? 'refused' : 'ALLOWED';
  r = await sb.rpc('testing_save_student', { p_school: other, p_day: id, p_id: null, p: { first: 'A', last: 'B', slot: '4pm' } }); o.add = r.error ? 'refused' : 'ALLOWED';
  return o; }"""
def signin(who, school, w=1280, h=900):
    b, ctx, pg = launch(PW, w, h); c = creds(who); pg.goto(url_for(school)); pg.wait_for_selector('#login-email'); token_ready(pg)
    pg.fill('#login-email', c['email']); pg.fill('#login-password', c['password']); pg.click('#login-submit')
    pg.wait_for_selector('.tabs, .auth p.error', timeout=30000); return b, ctx, pg
def denied(who, school):
    b, ctx, pg = signin(who, school)
    check(pg.locator('#mfa-code').count() == 0, f'{who}: no 2-step prompt in the {school} app')
    check(pg.locator('.auth p.error').count() == 1 and f'does not have access to the {school} belt testing app' in pg.inner_text('.auth'), f'{who} is refused by the {school} app')
    a = pg.evaluate(ATTACK, school)
    check(a['days'] in (0, 'err') and a['students'] in (0, 'err') and a['newDay'] == 'refused' and a['archive'] == 'refused' and a['import'] == 'refused' and a['add'] == 'refused', f'{who}: database refuses everything for {school} {a}')
    b.close()

# ---- owner + head_inv on live Inverness (read only) ----
for who in ('owner', 'head_inv'):
    b, ctx, pg = signin(who, 'Inverness'); check(pg.locator('#mfa-code').count() == 0 and pg.locator('.tabs').count() == 1, f'{who}: signs in to Inverness with password only')
    pg.wait_for_function('() => TA_STORE.state.loaded')
    day = pg.evaluate('TA_STORE.state.day'); check(day and day['name'] == 'November 2026' and day['status'] == 'active', f'{who}: app opens on the active day "November 2026"')
    check(pg.evaluate('TA_STORE.state.students.length') == 80, f'{who}: 80 Inverness students in that day')
    pg.goto(url_for('Inverness') + '#/slot/6pm'); pg.wait_for_selector('.row[data-id]')
    n = pg.locator('.row[data-id]').count(); check(n > 0 and pg.locator('.row[data-id] select.time-select:visible').count() == n, f'{who}: time dropdown visible on every row ({n})')
    check(pg.locator('#add-student').count() == 1, f'{who}: Add student available')
    pg.goto(url_for('Inverness') + '#/days'); pg.wait_for_selector('#archive-day'); check(pg.locator('#new-day').count() == 1, f'{who}: Archive / New testing day buttons available')
    if who == 'owner':
        pg.goto(url_for('Inverness') + '#/slot/6pm'); pg.wait_for_selector('.row[data-id]'); pg.wait_for_timeout(600); pg.screenshot(path=OUT + 'time-control-inverness-desktop.png')
        pg.locator('.row[data-id]').first.locator('.namebtn').click(); pg.wait_for_timeout(300)
        pg.locator('.row[data-id] input[type=checkbox]').nth(1).check(); pg.wait_for_selector('#change-time'); pg.wait_for_timeout(300); pg.screenshot(path=OUT + 'time-bulk-inverness-desktop.png')
        pg.goto(url_for('Inverness') + '#/days'); pg.wait_for_selector('#archive-day'); pg.wait_for_timeout(300); pg.screenshot(path=OUT + 'testing-day-controls-inverness-desktop.png')
    b.close()
# phone width screenshot (owner, live Inverness, read only)
b, ctx, pg = signin('owner', 'Inverness', 390, 844); pg.wait_for_function('() => TA_STORE.state.loaded'); pg.goto(url_for('Inverness') + '#/slot/6pm'); pg.wait_for_selector('.row[data-id]'); pg.wait_for_timeout(600)
check(pg.locator('.row[data-id] select.time-select:visible').count() == pg.locator('.row[data-id]').count(), 'phone width: time dropdown visible on every row')
pg.screenshot(path=OUT + 'time-control-inverness-phone.png'); pg.goto(url_for('Inverness') + '#/days'); pg.wait_for_selector('#archive-day'); pg.wait_for_timeout(300); pg.screenshot(path=OUT + 'testing-day-controls-inverness-phone.png'); b.close()

# ---- head_hoo: full use of Hoover; real users have 2-step set up on the staff site: it must not be asked ----
b, ctx, pg = signin('head_hoo', 'Hoover'); pg.wait_for_function('() => TA_STORE.state.loaded')
check(pg.evaluate('TA_STORE.state.day && TA_STORE.state.day.status') == 'active', 'head_hoo: Hoover app opens on its active day')
r = pg.evaluate("""async () => { const sb = TA_STORE.sb; const e = await sb.auth.mfa.enroll({ factorType: 'totp', friendlyName: 'x' }); return e.error ? { err: e.error.message } : { id: e.data.id, secret: e.data.totp.secret }; }""")
c = creds('head_hoo'); c['totp_secret'] = r['secret']; save_creds(c, 'head_hoo')
v = pg.evaluate("""async ([id, code]) => { const sb = TA_STORE.sb; const ch = await sb.auth.mfa.challenge({ factorId: id }); const vr = await sb.auth.mfa.verify({ factorId: id, challengeId: ch.data.id, code }); return vr.error ? vr.error.message : 'ok'; }""", [r['id'], fresh_code(r['secret'])])
check(v == 'ok', 'head_hoo now has a verified 2-step factor (like the real accounts)')
pg.evaluate("TA_STORE.sb.auth.signOut()"); b.close()
b, ctx, pg = signin('head_hoo', 'Hoover'); check(pg.locator('#mfa-code').count() == 0 and pg.locator('.tabs').count() == 1, 'head_hoo with 2-step enrolled still signs in with password only (no prompt)')
pg.wait_for_function('() => TA_STORE.state.loaded')
pg.goto(url_for('Hoover') + '#/import'); pg.wait_for_selector('#csv-file', state='attached'); pg.set_input_files('#csv-file', CSV); pg.wait_for_selector('#do-import'); pg.click('#do-import'); pg.wait_for_selector('.result', timeout=40000)
s = [pg.locator('.stat').nth(i).inner_text().split()[0] for i in range(3)]; check(s == ['80', '0', '0'], f'head_hoo: imports into the active Hoover day {s}')
pg.goto(url_for('Hoover') + '#/slot/6pm'); pg.wait_for_selector('.row[data-id]'); f = pg.locator('.row[data-id]').first; sid = f.get_attribute('data-id'); f.locator('select.time-select').select_option('4pm')
pg.wait_for_function("() => { const s = document.querySelector('#sync'); return s && s.classList.contains('saved'); }")
check(pg.evaluate("(id) => TA_STORE.slotOf(TA_STORE.state.students.find(s => s.id === id))", sid) == '4pm', 'head_hoo: changes a student\'s testing time')
a = pg.evaluate(ATTACK, 'Inverness'); check(a['days'] == 0 and a['students'] == 0 and a['newDay'] == 'refused' and a['archive'] == 'refused' and a['import'] == 'refused' and a['add'] == 'refused', f'head_hoo: cannot touch Inverness days/students {a}')
b.close()
denied('head_hoo', 'Inverness')
denied('head_inv', 'Hoover')
denied('other', 'Inverness'); denied('other', 'Hoover')
# anonymous
b, ctx, pg = launch(PW); pg.goto(url_for('Hoover')); pg.wait_for_selector('#login-email')
r = pg.evaluate("""async () => { const sb = TA_STORE.sb; const a = await sb.from('testing_days').select('id').limit(3); const n = await sb.rpc('testing_new_day', { p_school: 'Hoover', p_name: 'x', p_date: null, p_archive_current: true }); return [a.error ? 'err' : a.data.length, n.error ? 'refused' : 'ALLOWED']; }""")
check(r[0] in (0, 'err') and r[1] == 'refused', f'anonymous: no days, cannot create {r}'); b.close()
summary()
