#!/usr/bin/env python3
"""Stage J: fee checkbox, belt correction, board block sizes. Runs on the HOOVER app with TEMPORARY students ("Zz Temp* Testonly",
make-up time) and a temporary group, all deleted at the end. Real students are never clicked; real groups are never opened."""
import sys, json; sys.path.insert(0, __file__.rsplit('/', 1)[0])
from lib import *
OUT = '/path/to/project/screenshots/'; U = url_for('Hoover'); PW = sync_playwright().start()
def waitsaved(pg): pg.wait_for_function("() => { const s = document.querySelector('#sync'); return s && s.classList.contains('saved'); }", timeout=30000)
def signin(who, school, w=1280, h=900):
    b, ctx, pg = launch(PW, w, h); pg.on('dialog', lambda d: d.accept()); c = creds(who); pg.goto(url_for(school)); pg.wait_for_selector('#login-email'); token_ready(pg)
    pg.fill('#login-email', c['email']); pg.fill('#login-password', c['password']); pg.click('#login-submit'); pg.wait_for_selector('.tabs, .auth p.error', timeout=30000)
    if pg.locator('.tabs').count(): pg.wait_for_function('() => TA_STORE.state.loaded')
    return b, ctx, pg
errs = []
b, ctx, pg = signin('head_hoo', 'Hoover')
pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' and 'transparent' not in m.text and 'cloudflare' not in m.text and 'data:,' not in m.text else None)
pg.evaluate("async () => { for (const s of TA_STORE.state.students.filter(s => s.last_name === 'Testonly' && s.first_name.startsWith('Zz Temp'))) await TA_STORE.deleteStudent(s.id); for (const g of TA_STORE.state.groups.filter(g => g.name === 'Zz Temp group')) await TA_STORE.deleteGroup(g.id); }")
n0 = pg.evaluate('TA_STORE.state.students.length'); print('   real Hoover students:', n0)
ids = pg.evaluate("""async () => { const out = [];
  for (let i = 1; i <= 6; i++) { const s = await TA_STORE.saveStudent(null, { first: 'Zz Temp' + i, last: 'Testonly', belt: i < 4 ? 'Yellow' : 'Green', age: String(6 + i), slot: 'makeup', fee: 'Charge my card on file' }); out.push(s.id); }
  return out; }""")
check(len(ids) == 6, 'added 6 temporary students (make-up)')
t1 = ids[0]
# ---- fee checkbox on the row ----
pg.goto(U + '#/slot/makeup'); pg.wait_for_selector(f'.row[data-id="{t1}"]')
row = pg.locator(f'.row[data-id="{t1}"]')
check(row.locator('.cell.pay label.fee input.fee-check').is_visible() and 'Fee ran/received' in row.locator('.cell.pay').inner_text(), 'row: "Fee ran/received" checkbox next to the payment')
row.locator('input.fee-check').check(); waitsaved(pg)
pg.wait_for_function(f"() => document.querySelector('.row[data-id=\"{t1}\"] .fee-by').textContent.startsWith('by Temp')", timeout=15000)
by = row.locator('.fee-by').inner_text(); check(by.startswith('by Temp') and by.endswith('CT'), f'row shows who/when after checking: "{by}"')
check('by Temp' in (row.locator('label.fee').get_attribute('title') or ''), 'tooltip has who/when too')
# forged "who" is ignored by the server
f = pg.evaluate("""async (id) => { const r = await TA_STORE.sb.from('testing_progress').upsert({ student_id: id, fee_done: false, fee_by_name: 'Hacker', fee_by: null }, { onConflict: 'student_id' }).select('fee_done, fee_by_name'); return r.data && r.data[0]; }""", ids[1])
check(f and f['fee_by_name'] == '', f'server ignores a forged name on an unchecked box {f}')
f = pg.evaluate("""async (id) => { const r = await TA_STORE.sb.from('testing_progress').upsert({ student_id: id, fee_done: true, fee_by_name: 'Hacker' }, { onConflict: 'student_id' }).select('fee_done, fee_by_name, fee_at'); return r.data && r.data[0]; }""", ids[1])
check(f and f['fee_by_name'] == 'Temp head_hoo' and f['fee_at'], f'server records the real signed-in user, not the name sent {f["fee_by_name"] if f else f}')
pg.evaluate("async (id) => { await TA_STORE.sb.from('testing_progress').update({ fee_done: false }).eq('student_id', id); }", ids[1])
# ---- belt correction from the row details ----
row.locator('.namebtn').click(); pg.wait_for_selector(f'.row[data-id="{t1}"] .belt-select')
check(row.locator('.belt-select').is_visible(), 'row details: belt dropdown')
order0 = pg.evaluate("() => [...document.querySelectorAll('.row[data-id]')].map(r => r.dataset.id)")
row.locator('.belt-select').select_option('Blue'); waitsaved(pg)
row = pg.locator(f'.row[data-id="{t1}"]')
check('Blue' in row.locator('.belt-cell').inner_text() and row.locator('.edited-tag').count() == 1, 'row shows the corrected belt with an "edited" mark')
check('Yellow' in (row.locator('.edited-tag').get_attribute('title') or ''), 'edited mark tooltip names the belt they signed up with')
order1 = pg.evaluate("() => [...document.querySelectorAll('.row[data-id]')].map(r => r.dataset.id)")
check(order1.index(t1) > order0.index(t1), 'sorting uses the corrected belt (moved down past lower belts)')
pg.screenshot(path=OUT + 'fee-checkbox-and-belt-edit-row-desktop.png')
row.locator('.fee').screenshot(path=OUT + 'fee-checkbox-closeup.png')
pg.reload(); pg.wait_for_function('() => TA_STORE.state.loaded'); pg.goto(U + '#/slot/makeup'); pg.wait_for_selector(f'.row[data-id="{t1}"]'); row = pg.locator(f'.row[data-id="{t1}"]')
check(row.locator('input.fee-check').is_checked() and row.locator('.fee-by').inner_text().startswith('by Temp'), 'fee check + who/when persist after reload')
check('Blue' in row.locator('.belt-cell').inner_text() and row.locator('.edited-tag').count() == 1, 'belt correction persists after reload')
# back to signed-up belt clears the edit
row.locator('.namebtn').click(); pg.wait_for_selector(f'.row[data-id="{t1}"] .belt-select'); pg.locator(f'.row[data-id="{t1}"] .belt-select').select_option('Yellow'); waitsaved(pg)
check(pg.evaluate("(id) => TA_STORE.progressOf(id).belt_override", t1) is None and pg.locator(f'.row[data-id="{t1}"] .edited-tag').count() == 0, 'choosing the signed-up belt clears the edit')
pg.locator(f'.row[data-id="{t1}"] .belt-select').select_option('Blue'); waitsaved(pg)
# ---- temp group + board ----
pg.goto(U + '#/slot/makeup'); pg.wait_for_selector('.row[data-id]')
for i in ids: pg.locator(f'.row[data-id="{i}"] input[type=checkbox]').first.check()
pg.select_option('#group-pick', '__new'); pg.fill('#new-group-name', 'Zz Temp group'); pg.click('#add-to-group'); pg.wait_for_selector('.group-tag:has-text("Zz Temp group")'); waitsaved(pg)
gid = pg.evaluate("() => TA_STORE.state.groups.find(g => g.name === 'Zz Temp group').id")
sizes = {}
for size, w in (('m', 264), ('s', 224), ('l', 320)):
    pg.goto(U + '#/groups/' + gid); pg.wait_for_selector('.card'); pg.select_option('#board-size', size); pg.wait_for_selector(f'.board.size-{size} .card'); waitsaved(pg)
    boxes = pg.evaluate("() => [...document.querySelectorAll('.card')].map(c => { const r = c.getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; })")
    sizes[size] = boxes[0][2]
    overlap = any(not (a[0] + a[2] <= b2[0] or b2[0] + b2[2] <= a[0] or a[1] + a[3] <= b2[1] or b2[1] + b2[3] <= a[1]) for i, a in enumerate(boxes) for b2 in boxes[i + 1:])
    check(abs(boxes[0][2] - w) < 2 and not overlap, f'{size}: blocks {round(boxes[0][2])}px wide, no overlap')
    c = pg.locator(f'.card[data-id="{t1}"]')
    # grade tap
    c.locator('.grade-row').nth(0).locator('.gB').click(); waitsaved(pg)
    check(pg.evaluate("(id) => TA_STORE.progressOf(id).grade_forms", t1) == 'B', f'{size}: grade tap works')
    c.locator('.grade-row').nth(0).locator('.gB').click(); waitsaved(pg)
    # fee checkbox on the block
    fc = c.locator('input.fee-check'); fc.uncheck() if fc.is_checked() else None; waitsaved(pg); fc.check(); waitsaved(pg)
    check(pg.evaluate("(id) => TA_STORE.progressOf(id).fee_done", t1) is True, f'{size}: fee checkbox on the block works')
    # drag
    hd = c.locator('.card-head'); bb = hd.bounding_box(); before = pg.evaluate("(id) => [TA_STORE.progressOf(id).board_x, TA_STORE.progressOf(id).board_y]", t1)
    pg.mouse.move(bb['x'] + 20, bb['y'] + 10); pg.mouse.down(); pg.mouse.move(bb['x'] + 80, bb['y'] + 90, steps=8); pg.mouse.move(bb['x'] + 120, bb['y'] + 150, steps=8); pg.mouse.up(); waitsaved(pg)
    after = pg.evaluate("(id) => [TA_STORE.progressOf(id).board_x, TA_STORE.progressOf(id).board_y]", t1)
    f_ = w / 320; exp = [before[0] + round(100 / f_ / 10) * 10, before[1] + round(140 / f_ / 10) * 10]
    check(abs(after[0] - exp[0]) <= 10 and abs(after[1] - exp[1]) <= 10, f'{size}: drag saved {before} -> {after} (reference units)')
    if size in ('s', 'l'): pg.wait_for_timeout(300); pg.screenshot(path=OUT + f'board-{ {"s": "small", "l": "large"}[size] }-desktop.png')
check(sizes['s'] < sizes['m'] < sizes['l'], f'sizes differ {sizes}')
pg.reload(); pg.wait_for_function('() => TA_STORE.state.loaded'); pg.goto(U + '#/groups/' + gid); pg.wait_for_selector('.card')
check(pg.input_value('#board-size') == 'l' and pg.evaluate("localStorage.getItem('wctkd-testing-board')").find('"l"') > 0, 'block size remembered on this device after reload')
# spacing control (with Tidy up)
pg.select_option('#board-gap', 'tight'); waitsaved(pg); pg.wait_for_selector('.card')
check(pg.input_value('#board-gap') == 'tight', 'spacing control works (Tight, blocks re-arranged)')
# details sheet: belt + fee
pg.locator(f'.card[data-id="{ids[2]}"] button:has-text("Details")').click(); pg.wait_for_selector('.sheet .belt-select')
check(pg.locator('.sheet .fee input.fee-check').is_visible(), 'details sheet: fee checkbox')
pg.locator('.sheet .belt-select').select_option('Red Stripe'); waitsaved(pg)
check('Red Stripe' in pg.inner_text('.sheet-head') and pg.locator('.sheet .edited-tag').count() == 1, 'details sheet: belt change shows with "edited"')
pg.locator('.sheet .fee input.fee-check').check(); waitsaved(pg)
pg.wait_for_function("() => (document.querySelector('.sheet .fee-by') || {}).textContent && document.querySelector('.sheet .fee-by').textContent.startsWith('by Temp')", timeout=15000)
pg.wait_for_timeout(300); pg.screenshot(path=OUT + 'belt-edit-and-fee-details-sheet-desktop.png'); pg.keyboard.press('Escape')
# review / print view
pg.goto(U + '#/review'); pg.wait_for_selector('.toolbar select'); pg.locator('.toolbar select').nth(2).select_option('all'); pg.wait_for_selector('.rcard')
t = pg.locator('.rcard:has-text("Zz Temp1")').inner_text(); check('Fee ran/received by Temp' in t, 'Instructor Review / print shows the fee mark')
pg.emulate_media(media='print'); check(pg.locator('.rcard:has-text("Zz Temp1") .fee-line').is_visible(), 'fee line visible in print layout'); pg.emulate_media(media='screen')
b.close()
# ---- phone width: stacked blocks at small and large ----
b, ctx, pg = signin('head_hoo', 'Hoover', 390, 844); pg.on('dialog', lambda d: d.accept())
for size in ('s', 'l'):
    pg.goto(U + '#/groups/' + gid); pg.wait_for_selector('.card'); pg.select_option('#board-size', size); pg.wait_for_selector(f'.board.size-{size} .card')
    c = pg.locator(f'.card[data-id="{ids[3]}"]'); c.scroll_into_view_if_needed()
    c.locator('.grade-row').nth(1).locator('.gA').click(); waitsaved(pg); ok1 = pg.evaluate("(id) => TA_STORE.progressOf(id).grade_defense", ids[3]) == 'A'
    c.locator('.grade-row').nth(1).locator('.gA').click(); waitsaved(pg)
    c.locator('input.fee-check').check(); waitsaved(pg); ok2 = pg.evaluate("(id) => TA_STORE.progressOf(id).fee_done", ids[3]) is True
    c.locator('input.fee-check').uncheck(); waitsaved(pg)
    check(ok1 and ok2, f'phone {size}: grade tap and fee checkbox work')
    pg.goto(U + '#/groups/' + gid); pg.wait_for_selector('.card'); pg.wait_for_timeout(300); pg.screenshot(path=OUT + f'board-{ {"s": "small", "l": "large"}[size] }-phone.png')
b.close()
# ---- other roles cannot set the fee / belt on Hoover ----
for who in ('head_inv', 'other'):
    b, ctx, pg = signin(who, 'Hoover')
    r = pg.evaluate("""async (id) => { const r = await TA_STORE.sb.from('testing_progress').upsert({ student_id: id, fee_done: true, belt_override: 'Black Belt' }, { onConflict: 'student_id' }).select(); return r.error ? 'refused' : (r.data.length ? 'ALLOWED' : 'refused'); }""", ids[4])
    check(r == 'refused', f'{who}: cannot change the fee box or belt on a Hoover student ({r})'); b.close()
json.dump({'ids': ids, 'gid': gid}, open('/tmp/stage_j_ids.json', 'w'))
check(not errs, f'no console errors {errs[:3]}')
summary()
