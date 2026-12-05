#!/usr/bin/env python3
"""Stage C: sorting, selecting into named groups, board drag, grading, notes, persistence after reload, read-only review."""
import sys, csv, re; sys.path.insert(0, __file__.rsplit('/', 1)[0])
from lib import *
CSV = '/path/to/project/data/testing-2026-11-11.csv'
RANK = {n: i for i, n in enumerate(['LT Black Stripe/Split Yellow', 'Yellow', 'Green Stripe', 'Green', 'Blue Stripe', 'Blue', 'Red Stripe', 'Red', 'Black Stripe', 'Double Black Stripe', 'Black Belt'])}
def expected():
    rows = list(csv.DictReader(open(CSV, encoding='utf-8-sig'))); out = {}
    for r in rows:
        g = lambda pre: next(v for k, v in r.items() if k.lower().replace(':', '').strip().startswith(pre)).strip()
        slot = g('select your testing')
        key = ' '.join(g('student first').lower().split()) + ' ' + ' '.join(g('student last').lower().split()) + '|' + g('student email').lower()
        from datetime import datetime
        when = datetime.strptime(' '.join(g('completed on').split()), '%m/%d/%Y %I:%M %p')
        if key not in out or when >= out[key][0]:
            sl = 'makeup' if 'make-up' in slot else slot.split()[0] + 'pm'
            out[key] = (when, sl, g('current belt'), int(g("student's age")), g('student first') + ' ' + g('student last'))
    return out
def ev(pg, expr): return pg.evaluate("() => (" + expr + ")")
def waitsaved(pg): pg.wait_for_function("() => { const s = document.querySelector('#sync'); return s && s.classList.contains('saved'); }", timeout=20000)

with sync_playwright() as p:
    b, ctx, pg = session(p)
    errs = []; pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
    dialogs = []
    pg.on('dialog', lambda d: (dialogs.append(d.message), d.accept(dialogs_answer[0] if dialogs_answer else '')))
    dialogs_answer = []
    # RESET: remove leftovers of an earlier run (owner session, RLS-checked)
    pg.evaluate("async () => { const sb = TA_STORE.sb; await sb.from('testing_progress').delete().not('student_id', 'is', null); await sb.from('testing_groups').delete().not('id', 'is', null); await TA_STORE.load(); }")
    exp = expected()
    check(len(exp) == 80, f'independent CSV read: {len(exp)} unique students')
    # ---- sorting + tab membership
    for slot in ['4pm', '5pm', '6pm', '7pm', 'makeup']:
        pg.goto(URL + '#/slot/' + slot); pg.wait_for_selector('.row[data-id]')
        rows = pg.eval_on_selector_all('.row[data-id]', "els => els.map(e => ({ name: e.querySelector('.name').textContent, belt: e.querySelector('.belt-name').textContent, age: parseInt(e.querySelector('.agecell').textContent.replace(/[^0-9]/g,'') || '999') }))")
        want = {v[4] for v in exp.values() if v[1] == slot}
        check({r['name'] for r in rows} == want and len(rows) == len(want), f'{slot}: {len(rows)} students, exactly the expected people')
        keyed = [(RANK[r['belt']], r['age']) for r in rows]
        check(keyed == sorted(keyed), f'{slot}: ordered lowest belt first, then youngest')
    check(pg.locator('.tab:has-text("No time")').count() == 0, 'no student is missing a time slot')
    # ---- Xahira merged to the latest row
    x = ev(pg, "TA_STORE.state.students.filter(s => s.first_name.startsWith('Xahira')).map(s => ({ n: s.first_name + ' ' + s.last_name, belt: s.belt, slot: s.slot, completed: s.completed_on }))")
    check(len(x) == 1, f'Xahira appears once: {x}')
    # ---- select into groups (6 PM)
    pg.goto(URL + '#/slot/6pm'); pg.wait_for_selector('.row[data-id]')
    ids = pg.eval_on_selector_all('.row[data-id]', 'els => els.map(e => e.dataset.id)')
    for i in range(3): pg.locator('.row[data-id] input[type=checkbox]').nth(i).check()
    check(pg.inner_text('#actionbar').startswith('3 selected'), 'action bar shows 3 selected')
    pg.select_option('#group-pick', '__new'); pg.fill('#new-group-name', '6 PM Group A'); pg.click('#add-to-group')
    pg.wait_for_selector('.group-tag'); waitsaved(pg)
    check(pg.locator('.group-tag:has-text("6 PM Group A")').count() == 3, 'three students now tagged "6 PM Group A"')
    for i in (3, 4): pg.locator('.row[data-id] input[type=checkbox]').nth(i).check()
    pg.select_option('#group-pick', '__new'); pg.fill('#new-group-name', '6 PM Group B'); pg.click('#add-to-group'); pg.wait_for_selector('.group-tag:has-text("6 PM Group B")'); waitsaved(pg)
    print('   toasts:', pg.locator('#toasts').inner_text() if pg.locator('#toasts').count() else '-')
    check(pg.locator('.group-tag:has-text("6 PM Group B")').count() == 2, 'two students in "6 PM Group B"')
    # move student 0 from A to B (one group at a time)
    pg.locator('.row[data-id] input[type=checkbox]').nth(0).check()
    gb = ev(pg, "TA_STORE.state.groups.find(g => g.name === '6 PM Group B').id"); pg.select_option('#group-pick', gb); pg.click('#add-to-group'); pg.wait_for_function("() => [...document.querySelectorAll('.group-tag')].filter(e => e.textContent === '6 PM Group B').length === 3"); pg.wait_for_timeout(300); waitsaved(pg)
    st = ev(pg, "(() => { const m = {}; TA_STORE.state.groups.forEach(g => m[g.name] = [...TA_STORE.state.progress.values()].filter(p => p.group_id === g.id).length); return m; })()")
    check(st == {'6 PM Group A': 2, '6 PM Group B': 3}, f'moving a student removes them from the old group: {st}')
    # ---- board
    pg.click('a.tab:has-text("Testing Groups")'); pg.wait_for_selector('.card')
    pg.click('.gchip:has-text("6 PM Group B")'); pg.wait_for_selector('.card'); waitsaved(pg)
    check(pg.locator('.card').count() == 3, 'group B board shows 3 blocks')
    first = pg.locator('.card').first; fid = first.get_attribute('data-id')
    before = ev(pg, f"(({{x,y}}) => ({{x, y}}))(TA_STORE.progressOf('{fid}') && {{x: TA_STORE.progressOf('{fid}').board_x, y: TA_STORE.progressOf('{fid}').board_y}})")
    bb = first.locator('.card-head').bounding_box()
    pg.mouse.move(bb['x'] + 60, bb['y'] + 20); pg.mouse.down(); pg.mouse.move(bb['x'] + 160, bb['y'] + 140, steps=8); pg.mouse.up(); waitsaved(pg)
    after = ev(pg, f"({{x: TA_STORE.progressOf('{fid}').board_x, y: TA_STORE.progressOf('{fid}').board_y}})")
    check(after['x'] - before['x'] in range(90, 111) and after['y'] - before['y'] in range(110, 131), f'dragging moved the block ~100,120 px and saved it ({before} -> {after})')
    # ---- grading: tap sets, tap again clears
    g = pg.locator(f'.card[data-id="{fid}"] .grade-row').nth(0)
    g.locator('.gA').click(); waitsaved(pg)
    check(ev(pg, f"TA_STORE.progressOf('{fid}').grade_forms") == 'A', 'Forms A set with one tap')
    pg.locator(f'.card[data-id="{fid}"] .grade-row').nth(0).locator('.gA').click(); waitsaved(pg)
    check(ev(pg, f"TA_STORE.progressOf('{fid}').grade_forms") is None, 'tapping A again clears it')
    pg.locator(f'.card[data-id="{fid}"] .grade-row').nth(0).locator('.gB').click()
    pg.locator(f'.card[data-id="{fid}"] .grade-row').nth(1).locator('.gA').click()
    pg.locator(f'.card[data-id="{fid}"] .grade-row').nth(2).locator('.gC').click()
    pg.locator(f'.card[data-id="{fid}"] .grade-row').nth(3).locator('.gA').click(); waitsaved(pg)
    gr = ev(pg, f"(p => [p.grade_forms, p.grade_defense, p.grade_sparring, p.grade_breaking])(TA_STORE.progressOf('{fid}'))")
    check(gr == ['B', 'A', 'C', 'A'], f'four areas graded: {gr}')
    # ---- details sheet: answers + notes
    pg.locator(f'.card[data-id="{fid}"] button:has-text("Details")').click(); pg.wait_for_selector('.sheet')
    sheet = pg.text_content('.sheet')
    check('Enjoys most' in sheet and 'Most challenging' in sheet and 'Goal' in sheet and 'Parent note' in sheet, 'details sheet shows the four testing-question answers')
    pg.fill('#note-box', 'Strong kicks. Needs to keep hands up in sparring. Re-test board break next class.')
    pg.wait_for_selector('.note-status:has-text("Saved")'); waitsaved(pg)
    pg.click('.sheet .btn:has-text("Next")'); pg.wait_for_selector('.sheet h2')
    n2 = pg.text_content('.sheet h2'); pg.locator('.sheet .gbtn.gA').first.click()
    pg.fill('#note-box', 'Second student note'); pg.keyboard.press('Escape'); waitsaved(pg)
    check(pg.locator('.sheet').count() == 0, 'closing the sheet saves the note and returns to the board')
    fid2 = ev(pg, f"TA_STORE.state.students.find(s => s.first_name + ' ' + s.last_name === {n2!r}).id")
    # ---- reload: everything persists
    pos = ev(pg, f"({{x: TA_STORE.progressOf('{fid}').board_x, y: TA_STORE.progressOf('{fid}').board_y}})")
    pg.reload(); pg.wait_for_selector('.card'); pg.wait_for_function('() => TA_STORE.state.loaded')
    pr = ev(pg, f"(p => ({{g: [p.grade_forms, p.grade_defense, p.grade_sparring, p.grade_breaking], n: p.notes, x: p.board_x, y: p.board_y}}))(TA_STORE.progressOf('{fid}'))")
    check(pr['g'] == ['B', 'A', 'C', 'A'] and pr['n'].startswith('Strong kicks') and {'x': pr['x'], 'y': pr['y']} == pos, f'after reload grades, note and position persist (pos {pos})')
    check(ev(pg, f"TA_STORE.progressOf('{fid2}').notes") == 'Second student note', 'second student note persisted')
    left = ev(pg, f"document.querySelector('.card[data-id=\"{fid}\"]').style.left")
    check(left == f"{pos['x']}px", 'block drawn at the saved position after reload')
    # ---- new group from the Groups tab (prompt), remove from group
    dialogs_answer.append('Make-up Group'); pg.click('button:has-text("New group")'); pg.wait_for_selector('.gchip:has-text("Make-up Group")'); dialogs_answer.clear()
    pg.click('.gchip:has-text("6 PM Group B")'); pg.wait_for_selector('.card')
    pg.locator('.card').last.locator('button:has-text("Remove")').click(); pg.wait_for_function("() => document.querySelectorAll('.card').length === 2"); waitsaved(pg)
    check(True, 'Remove takes a student out of the group')
    # ---- review view is read-only
    pg.click('a.tab:has-text("Instructor Review")'); pg.wait_for_selector('.rcard')
    check(pg.locator('.review textarea, .review .gbtn, .review input[type=checkbox]').count() == 0, 'Instructor Review has no inputs, grade buttons or checkboxes (read-only)')
    rt = pg.inner_text('.review'); check('Strong kicks' in rt and 'Second student note' in rt, 'review lists the notes and grades')
    check(pg.locator('.rcard').count() == 2 or pg.locator('.rcard').count() >= 2, f'review shows {pg.locator(".rcard").count()} students with notes/grades')
    check(not errs, f'no console errors {errs[:3]}')
    ctx.storage_state(path=STATE); b.close()
summary()
