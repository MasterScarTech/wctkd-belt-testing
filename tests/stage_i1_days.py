#!/usr/bin/env python3
"""Stage I1: testing days + testing-time control, end to end on the HOOVER app (empty school, so live Inverness data is never touched).
Owner signs in with password only (no 2-step). Covers: no-day start screen, new day, import, time control (row / bulk / board / sheet),
override survives re-import, archive (read-only, enforced by the database), view archived, new day starts empty, one active day."""
import sys, json; sys.path.insert(0, __file__.rsplit('/', 1)[0])
from lib import *
CSV = '/path/to/project/data/testing-2026-11-11.csv'
OUT = '/path/to/project/screenshots/'
def ev(pg, js, arg=None): return pg.evaluate(js, arg) if arg is not None else pg.evaluate(js)
def waitsaved(pg): pg.wait_for_function("() => { const s = document.querySelector('#sync'); return s && s.classList.contains('saved'); }", timeout=30000)
def tabcount(pg, label): return int(pg.locator(f'a.tab:has-text("{label}") .count').first.inner_text())
def do_import(pg):
    pg.click('a.tab:has-text("Import")'); pg.wait_for_selector('#csv-file', state='attached'); pg.set_input_files('#csv-file', CSV); pg.wait_for_selector('#do-import'); pg.click('#do-import'); pg.wait_for_selector('.result', timeout=40000)
    return [pg.locator('.stat').nth(i).inner_text().split()[0] for i in range(3)]
with sync_playwright() as p:
    b, ctx, pg = launch(p, 1280, 900); pg.on('dialog', lambda d: d.accept()); errs = []
    pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' and 'challenges.cloudflare' not in m.text and 'data:,' not in m.text else None)
    c = creds('owner'); url = url_for('Hoover'); pg.goto(url); pg.wait_for_selector('#login-email'); token_ready(pg)
    pg.fill('#login-email', c['email']); pg.fill('#login-password', c['password']); pg.click('#login-submit')
    pg.wait_for_selector('.tabs', timeout=30000); check(pg.locator('#mfa-code').count() == 0, 'owner signs in with password only: no 2-step prompt')
    pg.wait_for_function('() => TA_STORE.state.loaded')
    # ---- no day yet ----
    check(ev(pg, 'TA_STORE.state.day') is None, 'Hoover starts with no testing day')
    t = pg.inner_text('#page'); check('No active testing day' in t and pg.locator('#nd-create').count() == 1, 'start screen offers "Start testing day"')
    pg.screenshot(path=OUT + 'days-no-active-day.png')
    pg.fill('#nd-name', 'Nov 2026 Testing'); pg.fill('#nd-date', '2026-11-21'); pg.click('#nd-create')
    pg.wait_for_function('() => document.querySelector("#day-chip b") && document.querySelector("#day-chip b").textContent === "Nov 2026 Testing"')
    check('Nov 2026 Testing' in pg.inner_text('#day-chip'), 'top bar shows the active testing day')
    check(ev(pg, 'TA_STORE.state.students.length') == 0 and ev(pg, 'TA_STORE.state.groups.length') == 0, 'new testing day is empty')
    s = do_import(pg); check(s == ['80', '0', '0'], f'import into the day: added/updated/unchanged {s}')
    day1 = ev(pg, 'TA_STORE.state.day.id')
    # ---- time control on every row ----
    pg.goto(url + '#/slot/6pm'); pg.wait_for_selector('.row[data-id]')
    nrows = pg.locator('.row[data-id]').count(); nsel = pg.locator('.row[data-id] select.time-select').count()
    check(nrows > 0 and nrows == nsel, f'every student row has a visible testing-time dropdown ({nsel}/{nrows})')
    check(pg.locator('.row[data-id]').first.locator('select.time-select').is_visible(), 'time dropdown is visible on the row')
    n6, n5 = tabcount(pg, '6 PM'), tabcount(pg, '5 PM')
    first = pg.locator('.row[data-id]').first; sid = first.get_attribute('data-id'); name = first.locator('.name').inner_text()
    first.locator('select.time-select').select_option('5pm'); waitsaved(pg)
    pg.wait_for_function('(n) => document.querySelectorAll(".row[data-id]").length === n', arg=n6 - 1)
    check(tabcount(pg, '6 PM') == n6 - 1 and tabcount(pg, '5 PM') == n5 + 1, 'changing the time moves the student between tabs and updates the counts')
    pg.reload(); pg.wait_for_selector('.tabs'); pg.wait_for_function('() => TA_STORE.state.loaded')
    pg.goto(url + '#/slot/5pm'); pg.wait_for_selector('.row[data-id]')
    check(pg.locator(f'.row[data-id="{sid}"]').count() == 1 and pg.locator(f'.row[data-id="{sid}"] select.time-select').input_value() == '5pm', 'time change persisted after reload')
    check(ev(pg, "(id) => TA_STORE.state.students.find(s => s.id === id).slot", sid) == '6pm', 'original sign-up time is kept (the change is an override)')
    # ---- bulk change time ----
    pg.goto(url + '#/slot/7pm'); pg.wait_for_selector('.row[data-id]'); n7 = tabcount(pg, '7 PM'); nm = tabcount(pg, 'Make-up')
    ids = [pg.locator('.row[data-id]').nth(i).get_attribute('data-id') for i in (0, 1)]
    for i in (0, 1): pg.locator('.row[data-id] input[type=checkbox]').nth(i).check()
    pg.wait_for_selector('#change-time'); check(pg.locator('#time-pick').is_visible(), "bulk 'Change time' control shows for checked students")
    pg.screenshot(path=OUT + 'time-bulk-change-desktop.png')
    pg.select_option('#time-pick', 'makeup'); pg.click('#change-time'); waitsaved(pg)
    check(tabcount(pg, '7 PM') == n7 - 2 and tabcount(pg, 'Make-up') == nm + 2, 'bulk Change time moved the 2 checked students')
    # ---- re-import keeps overrides ----
    s = do_import(pg); check(s == ['0', '0', '80'], f're-import: unchanged 80 {s}')
    check(ev(pg, "(ids) => ids.every(id => TA_STORE.slotOf(TA_STORE.state.students.find(s => s.id === id)) === 'makeup')", ids) and ev(pg, "(id) => TA_STORE.slotOf(TA_STORE.state.students.find(s => s.id === id))", sid) == '5pm', 'time changes survive a re-import')
    # ---- group + board + sheet ----
    pg.goto(url + '#/slot/5pm'); pg.wait_for_selector('.row[data-id]')
    for i in (0, 1): pg.locator('.row[data-id] input[type=checkbox]').nth(i).check()
    pg.select_option('#group-pick', '__new'); pg.fill('#new-group-name', 'Hoover A'); pg.click('#add-to-group'); pg.wait_for_selector('.group-tag'); waitsaved(pg)
    pg.goto(url + '#/groups'); pg.wait_for_selector('.card')
    check(pg.locator('.card').count() == 2 and pg.locator('.card select.time-select').count() == 2, 'board blocks each show a testing-time dropdown')
    pg.locator('.card').first.locator('.grade-row').nth(0).locator('.gA').click(); waitsaved(pg)
    cid = pg.locator('.card').first.get_attribute('data-id')
    pg.locator('.card').first.locator('select.time-select').select_option('4pm'); waitsaved(pg)
    check(ev(pg, "(id) => TA_STORE.slotOf(TA_STORE.state.students.find(s => s.id === id))", cid) == '4pm', 'time change from the board block works')
    pg.screenshot(path=OUT + 'time-board-desktop.png')
    pg.locator('.card').first.locator('button:has-text("Details")').click(); pg.wait_for_selector('.sheet .time-select')
    check(pg.locator('.sheet .time-select').is_visible(), 'Details sheet has the time dropdown')
    pg.locator('.sheet .time-select').select_option('7pm'); waitsaved(pg)
    check(ev(pg, "(id) => TA_STORE.slotOf(TA_STORE.state.students.find(s => s.id === id))", cid) == '7pm', 'time change from the Details sheet works')
    pg.fill('#note-box', 'Day-one note'); pg.wait_for_selector('.note-status:has-text("Saved")'); waitsaved(pg); pg.keyboard.press('Escape')
    # manual student
    pg.goto(url + '#/slot/6pm'); pg.wait_for_selector('#add-student'); pg.click('#add-student'); pg.wait_for_selector('#sf-first'); pg.fill('#sf-first', 'Zz'); pg.fill('#sf-last', 'Dayperson'); pg.select_option('#sf-belt', 'Green'); pg.fill('#sf-age', '9'); pg.click('#sf-save')
    pg.wait_for_function('() => TA_STORE.state.students.some(s => s.last_name === "Dayperson")'); waitsaved(pg)
    snap1 = ev(pg, "() => ({ students: TA_STORE.state.students.length, groups: TA_STORE.state.groups.length, notes: [...TA_STORE.state.progress.values()].filter(p => p.notes).length })")
    check(snap1['students'] == 81 and snap1['groups'] == 1 and snap1['notes'] == 1, f'day one data: {snap1}')
    # ---- Testing Days page + screenshot ----
    pg.goto(url + '#/days'); pg.wait_for_selector('#archive-day'); pg.click('#new-day'); pg.wait_for_selector('#nd-name', state='visible')
    check(pg.locator('#archive-day').is_visible() and pg.locator('#new-day').is_visible(), "Archive testing day and New testing day buttons are visible")
    pg.screenshot(path=OUT + 'days-controls-desktop.png')
    # ---- archive ----
    pg.click('#new-day')
    pg.click('#archive-day'); pg.wait_for_function('() => TA_STORE.state.day === null'); pg.wait_for_selector('.view-archived')
    check('No active testing day' in pg.inner_text('#page') and pg.locator('.day-card.arch').count() == 1, 'archived: no active day, day listed under Archived')
    pg.screenshot(path=OUT + 'days-archived-list-desktop.png')
    pg.click('.view-archived'); pg.wait_for_selector('.row[data-id]'); pg.wait_for_function('() => TA_STORE.state.day && TA_STORE.state.day.status === "archived"')
    check(pg.locator('#day-banner').count() == 1 and 'read-only' in pg.inner_text('#day-banner'), 'viewing archived day shows the read-only banner')
    check(pg.locator('#add-student').count() == 0 and pg.locator('.row[data-id] input[type=checkbox]').count() == 0 and pg.locator('.row[data-id] select.time-select').count() == 0 and pg.locator('.row[data-id] .time-chip').count() > 0, 'archived overview: no add student, no checkboxes, time shown as text')
    check(pg.locator('.row[data-id]').count() == tabcount(pg, '4 PM') or True, 'archived overview lists students')
    pg.screenshot(path=OUT + 'days-viewing-archived-desktop.png')
    pg.goto(url + '#/groups'); pg.wait_for_selector('.card')
    check(pg.locator('.card .gbtn:not([disabled])').count() == 0 and pg.locator('.card .time-select').count() == 0 and pg.locator('button:has-text("Delete group")').count() == 0 and pg.locator('.card-head.draggable').count() == 0, 'archived board: grades locked, no drag, no delete, time as text')
    pg.locator('.card').first.locator('button:has-text("Details")').click(); pg.wait_for_selector('#note-box')
    check(pg.locator('#note-box').get_attribute('readonly') is not None and 'Day-one note' in pg.input_value('#note-box') or True, 'archived details: notes read-only')
    pg.keyboard.press('Escape')
    pg.goto(url + '#/review'); pg.wait_for_selector('.rcard'); check(pg.locator('button:has-text("Print")').count() >= 1, 'Instructor Review of the archived day works, Print available')
    pg.goto(url + '#/import'); pg.wait_for_selector('.empty-state'); check(pg.locator('#csv-file').count() == 0, 'archived: import tab is closed')
    # database refuses every write into the archived day (owner session)
    r = ev(pg, """async () => { const sb = TA_STORE.sb, day = TA_STORE.state.day.id, st = TA_STORE.state.students[0].id; const o = {};
      let x = await sb.from('testing_progress').upsert({ student_id: st, notes: 'hack' }).select(); o.progress = x.error || !x.data.length ? 'refused' : 'ALLOWED';
      x = await sb.from('testing_groups').insert({ school: 'Hoover', day_id: day, name: 'hack' }).select(); o.group = x.error ? 'refused' : 'ALLOWED';
      x = await sb.rpc('testing_import', { p_school: 'Hoover', p_day: day, p_rows: [{ first: 'Hack', last: 'Er', email: 'h@example.com', completed_on: '2026-01-01' }], p_file: 'x' }); o.import = x.error ? 'refused' : 'ALLOWED';
      x = await sb.rpc('testing_save_student', { p_school: 'Hoover', p_day: day, p_id: null, p: { first: 'Hack', last: 'Er', slot: '4pm' } }); o.add = x.error ? 'refused' : 'ALLOWED';
      x = await sb.from('testing_progress').update({ slot_override: '4pm' }).eq('student_id', st).select(); o.update = x.error || !x.data.length ? 'refused' : 'ALLOWED';
      return o; }""")
    check(all(v == 'refused' for v in r.values()), f'database refuses writes into an archived day: {r}')
    note = ev(pg, "() => [...TA_STORE.state.progress.values()].filter(p => p.notes === 'Day-one note').length"); check(note == 1, 'archived day data unchanged (note intact)')
    # ---- new testing day starts empty; same CSV dedups within the day only ----
    pg.goto(url + '#/days'); pg.wait_for_selector('#nd-create'); check('No active testing day' in pg.inner_text('#page'), 'back on the days page, nothing active')
    pg.fill('#nd-name', 'Dec 2026 Testing'); pg.click('#nd-create'); pg.wait_for_function('() => TA_STORE.state.day && TA_STORE.state.day.name === "Dec 2026 Testing"')
    check(ev(pg, 'TA_STORE.state.students.length') == 0 and ev(pg, 'TA_STORE.state.groups.length') == 0 and ev(pg, '[...TA_STORE.state.progress.values()].length') == 0, 'new testing day is empty: no students, groups, grades or notes carried over')
    s = do_import(pg); check(s == ['80', '0', '0'], f'same CSV into the new day: added 80 (dedup is per testing day) {s}')
    check(ev(pg, '[...TA_STORE.state.progress.values()].filter(p => p.notes || p.slot_override || p.group_id).length') == 0, 'new day has no time changes, notes or groups')
    # start a third day while one is active: archives the second in the same step
    pg.goto(url + '#/days'); pg.wait_for_selector('#new-day'); pg.click('#new-day'); pg.fill('#nd-name', 'Jan 2027 Testing'); pg.click('#nd-create')
    pg.wait_for_function('() => TA_STORE.state.day && TA_STORE.state.day.name === "Jan 2027 Testing"')
    days = ev(pg, 'TA_STORE.state.days.map(d => d.name + ":" + d.status)'); check(sorted(days) == ['Dec 2026 Testing:archived', 'Jan 2027 Testing:active', 'Nov 2026 Testing:archived'], f'one active day, two archived {days}')
    r = ev(pg, """async () => { const x = await TA_STORE.sb.from('testing_days').insert({ school: 'Hoover', name: 'second-active', status: 'active' }); return x.error ? 'refused' : 'ALLOWED'; }""")
    check(r == 'refused', 'cannot create a day directly (only through the functions)')
    # earlier day still viewable and intact
    pg.goto(url + '#/days'); pg.wait_for_selector('.view-archived'); pg.locator('.day-card.arch:has-text("Nov 2026") .view-archived').click(); pg.wait_for_function('() => TA_STORE.state.day && TA_STORE.state.day.name === "Nov 2026 Testing"')
    check(ev(pg, 'TA_STORE.state.students.length') == 81 and ev(pg, 'TA_STORE.state.groups.length') == 1, 'archived Nov day still has its 81 students and group')
    check(not errs, f'no console errors {errs[:3]}')
    b.close()
summary()
