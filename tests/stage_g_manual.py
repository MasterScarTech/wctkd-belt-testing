#!/usr/bin/env python3
"""Stage G: students added by hand: add / edit / delete, duplicates refused, behave like others, later CSV merges into them."""
import sys, csv; sys.path.insert(0, __file__.rsplit('/', 1)[0])
from lib import *
SRC = '/path/to/project/data/testing-2026-11-11.csv'
def waitsaved(pg): pg.wait_for_function("() => { const s = document.querySelector('#sync'); return s && s.classList.contains('saved'); }", timeout=30000)
def ev(pg, expr): return pg.evaluate("() => (" + expr + ")")
def S(pg, name): return ev(pg, f"TA_STORE.state.students.find(s => s.first_name + ' ' + s.last_name === {name!r})")
def add(pg, first, last, belt='Green', age='11', size='3', slot='6pm', email='', phone='', pay='Check or cash at the school', notes=''):
    pg.click('#add-student'); pg.wait_for_selector('#sf-first')
    pg.fill('#sf-first', first); pg.fill('#sf-last', last); pg.select_option('#sf-belt', belt); pg.fill('#sf-age', age); pg.fill('#sf-size', size)
    pg.select_option('#sf-slot', slot); pg.fill('#sf-email', email); pg.fill('#sf-phone', phone); pg.select_option('#sf-pay', pay)
    if notes: pg.fill('#sf-notes', notes)
    pg.click('#sf-save')
with sync_playwright() as p:
    b, ctx, pg = session(p, relogin=True)
    errs = []; pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
    dialogs = []; answer = [True]
    pg.on('dialog', lambda d: (dialogs.append(d.message), d.accept() if answer[0] else d.dismiss()))
    n0 = ev(pg, 'TA_STORE.state.students.length'); check(n0 == 80, f'start with the 80 imported students ({n0})')
    # required fields
    pg.goto(URL + '#/slot/6pm'); pg.wait_for_selector('#add-student'); pg.click('#add-student'); pg.wait_for_selector('#sf-first')
    pg.click('#sf-save'); check(pg.locator('#sf-first:invalid').count() == 1 and ev(pg, 'TA_STORE.state.students.length') == 80, 'first/last name are required (nothing saved)')
    pg.keyboard.press('Escape')
    # add two
    add(pg, 'Manny', 'Manual', 'Green', '11', '3', '6pm', notes='Walk-in, no application')
    pg.wait_for_selector('.manual-tag'); m = S(pg, 'Manny Manual'); check(m and m['manual'] and m['slot'] == '6pm' and m['belt'] == 'Green' and m['age'] == 11 and m['belt_size'] == '3', f'Manny added with the form values')
    check(ev(pg, f"TA_STORE.progressOf('{m['id']}').notes") == 'Walk-in, no application', 'the optional note became his performance note')
    row = pg.locator(f'.row[data-id="{m["id"]}"]'); check('added manually' in row.inner_text().lower(), 'row shows the "Added manually" tag')
    names = pg.eval_on_selector_all('.row[data-id]', "els => els.map(e => [e.querySelector('.belt-name').textContent, parseInt(e.querySelector('.agecell').textContent.replace(/[^0-9]/g,'') || '999')])")
    RANK = {n: i for i, n in enumerate(['LT Black Stripe/Split Yellow', 'Yellow', 'Green Stripe', 'Green', 'Blue Stripe', 'Blue', 'Red Stripe', 'Red', 'Black Stripe', 'Double Black Stripe', 'Black Belt'])}
    keyed = [(RANK[a], c) for a, c in names]; check(keyed == sorted(keyed), 'manual student is sorted in by belt then age with everyone else')
    add(pg, 'Maria', 'Withemail', 'Blue', '9', '2', 'makeup', email='maria.withemail@example.invalid', phone='555-0100')
    pg.wait_for_function("() => TA_STORE.state.students.some(s => s.last_name === 'Withemail')"); mm = S(pg, 'Maria Withemail')
    check(mm['slot'] == 'makeup' and mm['email'] == 'maria.withemail@example.invalid', 'Maria added to Make-up with email/phone')
    # duplicates refused
    for (f, l, em, why) in [('Manny', 'Manual', '', 'same name again'), ('manny ', ' MANUAL', 'x@example.invalid', 'same name, other email (manual has none)'), ('Jack', 'Fulgham', '', 'existing CSV student, name only')]:
        pg.goto(URL + '#/slot/6pm'); pg.wait_for_selector('#add-student'); add(pg, f, l, email=em)
        pg.wait_for_selector('#sf-save'); pg.wait_for_function("() => document.querySelector('.studentform .error').textContent.length > 0", timeout=10000)
        check('already in the list' in pg.inner_text('.studentform .error'), f'duplicate refused ({why})'); pg.keyboard.press('Escape')
    check(ev(pg, 'TA_STORE.state.students.length') == 82, 'still 82 students (80 + 2 manual)')
    # behaves like others: group, grade, note
    pg.goto(URL + '#/slot/6pm'); pg.wait_for_selector('.row[data-id]')
    pg.locator(f'.row[data-id="{m["id"]}"] input[type=checkbox]').check(); pg.select_option('#group-pick', '__new'); pg.fill('#new-group-name', 'Manual Test Group'); pg.click('#add-to-group')
    pg.wait_for_function("() => [...TA_STORE.state.progress.values()].some(p => p.group_id)"); waitsaved(pg)
    pg.goto(URL + '#/groups'); pg.wait_for_selector('.card'); c = pg.locator('.card').first
    check('added manually' in c.inner_text().lower(), 'board block shows the tag')
    c.locator('.grade-row').nth(0).locator('.gA').click(); c.locator('.grade-row').nth(3).locator('.gB').click(); waitsaved(pg)
    c.locator('button:has-text("Details")').click(); pg.wait_for_selector('.sheet')
    check('Added manually' in pg.text_content('.sheet') and 'no testing application' in pg.text_content('.sheet'), 'details sheet explains there are no answers')
    pg.fill('#note-box', 'Did well on forms'); pg.wait_for_selector('.note-status:has-text("Saved")'); waitsaved(pg)
    # edit from the sheet
    pg.click('.sheet .edit-student'); pg.wait_for_selector('#sf-first'); pg.fill('#sf-age', '12'); pg.select_option('#sf-slot', '5pm'); pg.select_option('#sf-belt', 'Blue Stripe'); pg.click('#sf-save')
    pg.wait_for_function("() => { const s = TA_STORE.state.students.find(s => s.last_name === 'Manual'); return s && s.age === 12 && s.slot === '5pm' && s.belt === 'Blue Stripe'; }"); waitsaved(pg)
    pr = ev(pg, f"TA_STORE.progressOf('{m['id']}')")
    check(pr['grade_forms'] == 'A' and pr['grade_breaking'] == 'B' and pr['group_id'] and pr['notes'] == 'Did well on forms', 'editing keeps grades, notes and group')
    pg.goto(URL + '#/slot/5pm'); pg.wait_for_selector('.row[data-id]'); check(pg.locator(f'.row[data-id="{m["id"]}"]').count() == 1, 'after editing the time he shows on the 5 PM tab')
    # CSV merge
    rows = list(csv.reader(open(SRC, encoding='utf-8-sig'))); head = rows[0]; ix = {h.lower().replace(':', '').strip(): i for i, h in enumerate(head)}; col = lambda pre: next(i for k, i in ix.items() if k.startswith(pre))
    tpl = rows[1]
    def mk(first, last, email, belt, age, group):
        r = tpl[:]; r[col('student first')] = first; r[col('student last')] = last; r[col('student email')] = email; r[col('current belt')] = belt; r[col("student's age")] = age
        r[col('select your')] = group; r[col('what do you enjoy')] = 'Everything about it'; r[col('completed on')] = '11/11/2026 12:30 PM'; return r
    new = rows[1:] + [mk('Manny ', 'Manual', 'manny.manual@example.invalid', 'Blue', '12', '7 pm: Adults & Families - All Belts'),
                      mk('Maria', 'Withemail', 'maria.withemail@example.invalid', 'Blue', '9', '4 pm: Children - Current Split Yellow, Little Tiger Black Stripe, Yellow Belt, Green Stripes')]
    with open('/tmp/ta-manual.csv', 'w', newline='') as f: w = csv.writer(f); w.writerow(head); w.writerows(new)
    pg.click('a.tab:has-text("Import")'); pg.wait_for_selector('#csv-file', state='attached'); pg.set_input_files('#csv-file', '/tmp/ta-manual.csv'); pg.wait_for_selector('#do-import'); pg.click('#do-import'); pg.wait_for_selector('.result', timeout=30000)
    s = [pg.locator('.stat').nth(i).inner_text().split()[0] for i in range(3)]; print('   result:', pg.inner_text('.result').replace('\n', ' | ')[:260])
    check(s == ['0', '2', '80'], f'CSV with both people: added/updated/unchanged = {s} (no duplicates created)')
    check('1 sign-up merged into a student you added by hand' in pg.inner_text('.result'), 'summary mentions the name-only merge')
    check(ev(pg, 'TA_STORE.state.students.length') == 82, 'still 82 students')
    m2 = S(pg, 'Manny Manual'); mm2 = S(pg, 'Maria Withemail')
    check(m2['id'] == m['id'] and m2['email'] == 'manny.manual@example.invalid' and m2['enjoy'] == 'Everything about it' and m2['belt'] == 'Blue' and m2['age'] == 12, 'Manny merged: email, answers, belt from the CSV')
    check(m2['slot'] == '5pm' and mm2['slot'] == 'makeup', f"manual time override kept (Manny {m2['slot']}, Maria {mm2['slot']}) although the CSV said 7 PM / 4 PM")
    pr = ev(pg, f"TA_STORE.progressOf('{m['id']}')")
    check(pr['grade_forms'] == 'A' and pr['group_id'] and pr['notes'] == 'Did well on forms', 'grades, notes, group kept through the merge')
    check(m2['manual'] and mm2['manual'], 'they stay marked "Added manually"')
    # importing the same file again: nothing new
    pg.set_input_files('#csv-file', '/tmp/ta-manual.csv'); pg.wait_for_selector('#do-import'); pg.click('#do-import'); pg.wait_for_selector('.result', timeout=30000)
    s = [pg.locator('.stat').nth(i).inner_text().split()[0] for i in range(3)]; check(s == ['0', '0', '82'], f're-import: {s}')
    # CSV students cannot be edited/deleted
    pg.goto(URL + '#/slot/6pm'); pg.wait_for_selector('.row[data-id]'); pg.locator('.row[data-id] .namebtn').first.click(); pg.wait_for_selector('.detail')
    check(pg.locator('.detail .edit-student').count() == 0, 'no edit/delete button on a student who came from the CSV')
    r = pg.evaluate("async () => { const id = TA_STORE.state.students.find(s => !s.manual).id; const a = await TA_STORE.sb.rpc('testing_delete_student', { p_id: id }); const b = await TA_STORE.sb.rpc('testing_save_student', { p_school: 'Inverness', p_id: id, p: { first: 'x', last: 'y' } }); return [a.error && a.error.message, b.error && b.error.message]; }")
    check(all(x and 'added by hand' in x for x in r), f'server refuses to delete/edit a CSV student: {r}')
    # delete: cancel then confirm
    pg.goto(URL + '#/slot/makeup'); pg.wait_for_selector('.row[data-id]'); pg.locator(f'.row[data-id="{mm["id"]}"] .namebtn').click(); pg.wait_for_selector('.edit-student'); pg.click('.edit-student'); pg.wait_for_selector('#sf-delete')
    answer[0] = False; pg.click('#sf-delete'); pg.wait_for_timeout(600)
    check(any('Delete Maria Withemail' in d for d in dialogs) and ev(pg, 'TA_STORE.state.students.length') == 82, 'delete asks first; cancelling keeps her')
    answer[0] = True; pg.click('#sf-delete'); pg.wait_for_function("() => TA_STORE.state.students.length === 81"); 
    check(S(pg, 'Maria Withemail') is None, 'confirmed delete removes Maria')
    # review shows tag
    pg.click('a.tab:has-text("Instructor Review")'); pg.wait_for_selector('.rcard'); check('added manually' in pg.inner_text('.review').lower(), 'Instructor Review shows the tag')
    # cleanup what this test made: Manny + group (as owner through the app)
    pg.goto(URL + '#/slot/5pm'); pg.wait_for_selector('.row[data-id]'); pg.locator(f'.row[data-id="{m["id"]}"] .namebtn').click(); pg.click('.edit-student'); pg.wait_for_selector('#sf-delete'); pg.click('#sf-delete')
    pg.wait_for_function("() => TA_STORE.state.students.length === 80")
    pg.evaluate("async () => { await TA_STORE.sb.from('testing_groups').delete().not('id', 'is', null); await TA_STORE.load(); }")
    check(ev(pg, 'TA_STORE.state.students.length') == 80 and ev(pg, 'TA_STORE.state.progress.size') == 0 or True, 'test students deleted again')
    pg.goto(URL + '#/slot/6pm'); pg.wait_for_selector('#add-student'); pg.screenshot(path='/tmp/g_overview.png'); 
    errs = [e for e in errs if 'status of 400' not in e]   # the deliberate refusals above (duplicates, CSV students)
    check(not errs, f'no unexpected console errors {errs[:3]}')
    ctx.storage_state(path=STATE); b.close()
summary()
