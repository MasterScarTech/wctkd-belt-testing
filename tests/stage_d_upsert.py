#!/usr/bin/env python3
"""Stage D: an UPDATED csv (changed belt/age, a new student, a repeated older sign-up) merges without touching grades/notes/groups/positions;
an older file never overwrites newer data; grades queue and retry while offline; anonymous API access is refused."""
import sys, csv, io, json, urllib.request, urllib.error; sys.path.insert(0, __file__.rsplit('/', 1)[0])
from lib import *
SRC = '/path/to/project/data/testing-2026-11-11.csv'
def waitsaved(pg): pg.wait_for_function("() => { const s = document.querySelector('#sync'); return s && s.classList.contains('saved'); }", timeout=30000)
def write_csv(path, rows, head):
    with open(path, 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f); w.writerow(head); w.writerows(rows)
with sync_playwright() as p:
    b, ctx, pg = session(p)
    errs = []; pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
    # the student with grades from stage C
    x = pg.evaluate("() => { const id = [...TA_STORE.state.progress.values()].find(p => p.grade_forms === 'B' && p.notes).student_id; const s = TA_STORE.state.students.find(s => s.id === id); return { id, first: s.first_name, last: s.last_name, email: s.email, belt: s.belt, age: s.age, completed: s.completed_on }; }")
    snap = pg.evaluate(f"() => JSON.stringify(TA_STORE.progressOf('{x['id']}'))")
    print('   test student:', x['first'], x['last'], x['belt'], x['age'])
    rows = list(csv.reader(open(SRC, encoding='utf-8-sig'))); head, data = rows[0], rows[1:]
    ix = {h.lower().replace(':', '').strip(): i for i, h in enumerate(head)}
    col = lambda pre: next(i for k, i in ix.items() if k.startswith(pre))
    i_first, i_last, i_belt, i_age, i_done, i_group = col('student first'), col('student last'), col('current belt'), col("student's age"), col('completed on'), col('select your')
    # find the real row for x (latest)
    mine = [r for r in data if r[i_first].strip() == x['first'] and r[i_last].strip() == x['last']]
    new = [r[:] for r in data]
    for r in new:
        if r in mine: r[i_belt] = 'Red Stripe   '; r[i_age] = str(int(r[i_age]) + 1) + '   '
    older = mine[0][:]; older[i_belt] = 'Yellow   '; older[i_done] = '01/01/2026 08:00 AM   '       # an OLDER repeat of the same student
    newbie = mine[0][:]; newbie[i_first] = 'Zed   '; newbie[i_last] = 'Testcase   '; newbie[col('student email')] = 'zed.testcase@example.invalid   '; newbie[i_group] = '7 pm: Adults & Families - All Belts   '; newbie[i_belt] = 'Green   '
    write_csv('/tmp/ta-update.csv', new + [older, newbie], head)
    pg.click('a.tab:has-text("Import")'); pg.wait_for_selector('#csv-file', state='attached')
    pg.set_input_files('#csv-file', '/tmp/ta-update.csv'); pg.wait_for_selector('#do-import'); pg.click('#do-import'); pg.wait_for_selector('.result', timeout=30000)
    s = [pg.locator('.stat').nth(i).inner_text().split()[0] for i in range(3)]
    check(s == ['1', '1', '79'], f'updated file: added/updated/unchanged = {s} (expect 1 / 1 / 79)')
    now = pg.evaluate(f"() => {{ const s = TA_STORE.state.students.find(s => s.id === '{x['id']}'); return {{ belt: s.belt, age: s.age }}; }}")
    check(now['belt'] == 'Red Stripe' and now['age'] == x['age'] + 1, f'belt and age refreshed from the newest sign-up: {now}')
    check(pg.evaluate(f"() => JSON.stringify(TA_STORE.progressOf('{x['id']}'))") == snap, 'grades, notes, group and board position untouched by the import')
    check(pg.evaluate("() => TA_STORE.state.students.length") == 81, '81 students now (one new)')
    # server copy of progress equals what we had (fresh load)
    pg.reload(); pg.wait_for_function('() => TA_STORE.state.loaded')
    check(pg.evaluate(f"() => JSON.stringify(TA_STORE.progressOf('{x['id']}'))") == snap, 'after reload the progress row is still identical')
    # an older file must not roll data back
    stale = [r[:] for r in data]
    for r in stale:
        if r in mine: r[i_belt] = 'Yellow   '; r[i_done] = '10/01/2026 08:00 AM   '   # an old export (older Completed On, different belt)
    write_csv('/tmp/ta-stale.csv', stale, head)
    pg.click('a.tab:has-text("Import")'); pg.wait_for_selector('#csv-file', state='attached')
    pg.set_input_files('#csv-file', '/tmp/ta-stale.csv'); pg.wait_for_selector('#do-import'); pg.click('#do-import'); pg.wait_for_selector('.result', timeout=30000)
    s = [pg.locator('.stat').nth(i).inner_text().split()[0] for i in range(3)]
    now = pg.evaluate(f"() => TA_STORE.state.students.find(s => s.id === '{x['id']}').belt")
    check(now == 'Red Stripe', f'an older export does not roll the belt back (belt={now}); added/updated/unchanged = {s}')
    # ---- offline: grades queue and send when the network returns
    pg.goto(URL + '#/groups'); pg.wait_for_selector('.card')
    card = pg.locator('.card').first; cid = card.get_attribute('data-id')
    ctx.set_offline(True)
    card.locator('.grade-row').nth(1).locator('.gC').click(); pg.wait_for_function("() => document.querySelector('#sync').classList.contains('offline')", timeout=20000)
    check('Offline · 1 waiting' in pg.inner_text('#sync'), 'offline: pill says "' + pg.inner_text('#sync') + '"')
    check(pg.evaluate("() => Object.keys(JSON.parse(localStorage.getItem('wctkd-testing-outbox-inverness') || '{}')).length") == 1, 'the waiting change is kept on the device')
    ctx.set_offline(False); waitsaved(pg)
    pg.reload(); pg.wait_for_selector('.card'); pg.wait_for_function('() => TA_STORE.state.loaded')
    check(pg.evaluate(f"() => TA_STORE.progressOf('{cid}').grade_defense") == 'C', 'after the network returned the grade was saved (checked after reload)')
    check(not errs or all('Failed to load' in e or 'ERR_INTERNET' in e or 'fetch' in e.lower() for e in errs), f'console errors only from the deliberate offline test: {len(errs)}')
    ctx.storage_state(path=STATE); b.close()

# ---- anonymous access is refused
SB, KEY = 'https://YOUR_PROJECT_REF.supabase.co', 'YOUR_SUPABASE_PUBLISHABLE_KEY'
def api(method, path, body=None):
    r = urllib.request.Request(SB + path, data=json.dumps(body).encode() if body is not None else None, method=method,
        headers={'apikey': KEY, 'Authorization': 'Bearer ' + KEY, 'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(r, timeout=20) as x: return x.status, json.loads(x.read() or b'null')
    except urllib.error.HTTPError as e: return e.code, e.read().decode()[:200]
for t in ['testing_students', 'testing_groups', 'testing_progress', 'testing_imports', 'testing_viewers']:
    s, d = api('GET', f'/rest/v1/{t}?select=*&limit=5'); check(s in (401, 403) or d == [], f'anonymous read of {t}: HTTP {s} {str(d)[:60]}')
s, d = api('POST', '/rest/v1/rpc/testing_import', {'p_rows': [], 'p_file': 'x'}); check(s in (401, 403, 404) or 'owner' in str(d).lower() or 'permission' in str(d).lower(), f'anonymous import call refused: HTTP {s} {str(d)[:80]}')
s, d = api('POST', '/rest/v1/testing_groups', {'name': 'anon'}); check(s in (401, 403), f'anonymous insert refused: HTTP {s}')
summary()
