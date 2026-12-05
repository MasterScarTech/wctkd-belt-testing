#!/usr/bin/env python3
"""Stage L: the Kumdo testing app (kumdo-testing). Temporary logins; test students are "Zz * Testonly" from data/kumdo-test-sample*.csv
(fake names) and are deleted at the end. Creates Kumdo's first testing day "November 2026" if there is none (kept: it is the real day)."""
import sys, json, re; sys.path.insert(0, __file__.rsplit('/', 1)[0])
from lib import *
OUT = '/path/to/project/screenshots/kumdo/'; U = url_for('Kumdo'); PW = sync_playwright().start()
import os; os.makedirs(OUT, exist_ok=True)
CSV1 = '/path/to/project/data/kumdo-test-sample.csv'; CSV2 = '/path/to/project/data/kumdo-test-sample-v2.csv'
def waitsaved(pg): pg.wait_for_function("() => { const s = document.querySelector('#sync'); return s && s.classList.contains('saved'); }", timeout=30000)
def signin(who, url=U, w=1280, h=900):
    b, ctx, pg = launch(PW, w, h); pg.on('dialog', lambda d: d.accept()); c = creds(who); pg.goto(url); pg.wait_for_selector('#login-email'); token_ready(pg)
    pg.fill('#login-email', c['email']); pg.fill('#login-password', c['password']); pg.click('#login-submit')
    pg.wait_for_function("() => document.querySelector('.tabs') || /does not have access|not right|finish/.test((document.querySelector('main.auth') || {}).textContent || '')", timeout=30000)
    if pg.locator('.tabs').count(): pg.wait_for_function('() => TA_STORE.state.loaded')
    return b, pg
errs = []
def watch(pg): pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' and 'transparent' not in m.text and 'data:,' not in m.text and 'cloudflare' not in m.text else None)
CLEAN = """async () => { for (const s of TA_STORE.state.students.filter(s => s.manual && s.last_name === 'Testonly' && s.first_name.startsWith('Zz '))) await TA_STORE.deleteStudent(s.id);
  for (const g of TA_STORE.state.groups.filter(g => g.name.startsWith('Group ') || g.name.startsWith('Zz'))) { if (!TA_STORE.state.students.some(s => TA_STORE.progressOf(s.id).group_id === g.id)) await TA_STORE.deleteGroup(g.id); }
  await TA_STORE.load(); return [TA_STORE.state.students.length, TA_STORE.state.groups.length]; }"""
names = lambda pg: pg.evaluate("() => [...document.querySelectorAll('.row[data-id] .name')].map(e => e.textContent)")

# ---------- owner: day, tabs, import ----------
b, pg = signin('owner'); watch(pg)
check(pg.title().startswith('Kumdo Testing') and 'Kumdo Testing' in pg.text_content('.topbar'), 'Kumdo title and top bar')
if not pg.evaluate('!!TA_STORE.state.day'):
    pg.goto(U + '#/days'); pg.wait_for_selector('#nd-create'); pg.fill('#nd-name', 'November 2026'); pg.click('#nd-create')
    pg.wait_for_function('() => TA_STORE.state.day && TA_STORE.state.day.name === "November 2026"')
check(pg.evaluate('TA_STORE.state.day.name') == 'November 2026' and pg.evaluate("TA_STORE.state.day.school") == 'Kumdo', 'Kumdo testing day "November 2026" is active')
pg.evaluate(CLEAN)
tabs = pg.evaluate("() => [...document.querySelectorAll('nav.tabs a.tab')].map(a => a.firstChild.textContent.trim())")
check(tabs == ['Students', 'Testing Groups', 'Instructor Review', 'Import', 'Testing Days'], f'no time tabs: {tabs}')
pg.goto(U + '#/import'); pg.wait_for_selector('#csv-file'); pg.set_input_files('#csv-file', CSV1); pg.wait_for_selector('#do-import')
pv = pg.text_content('.preview'); check('4 rows' in pv and '3 unique' in pv and 'to look at' not in pv, f'preview: {pv.splitlines()[0]}')
pg.click('#do-import'); pg.wait_for_selector('.result'); r = pg.text_content(".result"); check(re.search(r'3\s*added', r), 'import 1: 3 added (repeat sign-up merged)')
# ---------- students tab ----------
pg.goto(U); pg.wait_for_selector('.row[data-id]')
check(pg.locator('.time-select').count() == 0 and pg.locator('.cell.timecell').count() == 0 and pg.locator('.cell.size').count() == 0, 'no time or size column / control')
check(names(pg) == ['Zz Mina Testonly', 'Zz Kenji Testonly', 'Zz Theo Testonly'], f'sash order (No Sash, Green, Red Stripe): {names(pg)}')
check('Current sash' in pg.text_content('.row.head') and 'Lowest sash first' in pg.text_content('.page-head'), 'sash wording')
ids = pg.evaluate("() => Object.fromEntries(TA_STORE.state.students.map(s => [s.first_name, s.id]))")
ken = ids['Zz Kenji']; row = pg.locator(f'.row[data-id="{ken}"]')
check('Green' in row.text_content() and row.locator('.belt-swatch').count() == 1, 'sash chip with swatch')
row.locator('.namebtn').click(); pg.wait_for_selector(f'.row[data-id="{ken}"] .belt-select')
d = pg.locator(f'.row[data-id="{ken}"] .detail').text_content()
check('Continuing next semester?' in d and 'Feedback' in d and 'Love the class' in d and 'Sparring with friends' in d, 'Kumdo answers in the student details')
opts = pg.eval_on_selector(f'.row[data-id="{ken}"] .belt-select', "s => [...s.options].map(o => o.value)")
check(opts == ['No Sash', 'White', 'Yellow', 'Green Stripe', 'Green', 'Blue Stripe', 'Blue', 'Red Stripe', 'Red', 'Black Stripe', 'Black'], 'sash dropdown has the 11 sashes in order')
pg.locator(f'.row[data-id="{ken}"] .belt-select').select_option('Black'); waitsaved(pg)
row = pg.locator(f'.row[data-id="{ken}"]')
check(row.locator('.edited-tag').count() == 1 and 'Black' in row.locator('.belt-cell').text_content(), 'sash edit shows EDITED')
check(names(pg)[-1] == 'Zz Kenji Testonly', 'sorting uses the edited sash (Black last)')
row.locator('input.fee-check').check(); waitsaved(pg)
pg.wait_for_timeout(300); pg.screenshot(path=OUT + 'kumdo-sash-edit-desktop.png')
# manual student
pg.click('#add-student'); pg.wait_for_selector('#sf-first')
check(pg.locator('#sf-slot').count() == 0 and pg.locator('#sf-size').count() == 0 and 'Current sash' in pg.text_content('.studentform'), 'add-student form: no time / size, says sash')
pg.fill('#sf-first', 'Zz Manual'); pg.fill('#sf-last', 'Testonly'); pg.select_option('#sf-belt', 'White'); pg.fill('#sf-age', '7'); pg.click('#sf-save')
pg.wait_for_function("() => TA_STORE.state.students.length === 4"); check(True, 'added a student by hand')
pg.goto(U); pg.wait_for_selector('.row[data-id]'); pg.evaluate('window.scrollTo(0,0)'); pg.wait_for_timeout(300); pg.screenshot(path=OUT + 'kumdo-overview-desktop.png')
# ---------- group + board + grades ----------
pg.click('label.selall input'); pg.select_option('#group-pick', '__new')
check(pg.input_value('#new-group-name') == 'Group A', 'suggested group name "Group A"')
pg.click('#add-to-group'); pg.wait_for_selector('.group-tag'); waitsaved(pg)
gid = pg.evaluate("() => TA_STORE.state.groups.find(g => g.name === 'Group A').id")
pg.goto(U + '#/groups/' + gid); pg.wait_for_selector('.card')
labels = pg.eval_on_selector(f'.card[data-id="{ken}"]', "c => [...c.querySelectorAll('.grade-label')].map(e => e.textContent)")
check(labels == ['Form', 'Gyukkum/Partner Defenses', 'Sparring', 'Dynamic Cut'], f'grade aspects: {labels}')
check(pg.locator('.card .time-select').count() == 0 and pg.locator('.card input.fee-check').count() == 4, 'blocks: no time control, fee box on every block')
c = pg.locator(f'.card[data-id="{ken}"]')
for i, g in enumerate('ABCA'): c.locator('.grade-row').nth(i).locator('.g' + g).click()
waitsaved(pg)
pr = pg.evaluate("(id) => { const p = TA_STORE.progressOf(id); return [p.grade_forms, p.grade_defense, p.grade_sparring, p.grade_breaking]; }", ken)
check(pr == ['A', 'B', 'C', 'A'], f'all four Kumdo grades saved {pr}')
for size, w in (('s', 224), ('l', 320)):
    pg.select_option('#board-size', size); pg.wait_for_selector(f'.board.size-{size} .card'); waitsaved(pg)
    check(abs(pg.locator('.card').first.bounding_box()['width'] - w) < 2, f'block size {size}')
hd = pg.locator(f'.card[data-id="{ken}"] .card-head'); bb = hd.bounding_box(); before = pg.evaluate("(id) => TA_STORE.progressOf(id).board_x", ken)
pg.mouse.move(bb['x'] + 20, bb['y'] + 10); pg.mouse.down(); pg.mouse.move(bb['x'] + 120, bb['y'] + 60, steps=10); pg.mouse.up(); waitsaved(pg)
check(pg.evaluate("(id) => TA_STORE.progressOf(id).board_x", ken) != before, 'drag saves the position')
pg.click('button:has-text("Tidy up")'); waitsaved(pg); pg.select_option('#board-size', 'm'); pg.wait_for_timeout(500); pg.evaluate('window.scrollTo(0,0)')
pg.screenshot(path=OUT + 'kumdo-board-desktop.png')
c.locator('button:has-text("Details")').click(); pg.wait_for_selector('#note-box')
sh = pg.text_content('.sheet'); check('Continuing next semester?' in sh and 'Dynamic Cut' in sh and pg.locator('.sheet .time-select').count() == 0 and pg.locator('.sheet .belt-select').count() == 1, 'details sheet: Kumdo answers, grades, sash dropdown, no time')
pg.fill('#note-box', 'Strong cuts; work on Gyukkum timing.'); pg.wait_for_selector('.note-status:has-text("Saved")'); waitsaved(pg)
pg.wait_for_timeout(300); pg.screenshot(path=OUT + 'kumdo-grades-details-desktop.png'); pg.keyboard.press('Escape')
pg.locator(f'.card[data-id="{ken}"]').screenshot(path=OUT + 'kumdo-grades-block-desktop.png')
# ---------- re-import: no duplicates, nothing clobbered ----------
pg.goto(U + '#/import'); pg.wait_for_selector('#csv-file'); pg.set_input_files('#csv-file', CSV2); pg.click('#do-import'); pg.wait_for_selector('.result')
r = pg.text_content(".result"); check(re.search(r'0\s*added', r) and re.search(r'1\s*updated', r), 'import 2: 0 added, 1 updated (Kenji changed sash/age in the file)')
st = pg.evaluate("""(id) => { const s = TA_STORE.state.students.find(x => x.id === id), p = TA_STORE.progressOf(id);
  return { n: TA_STORE.state.students.length, belt: s.belt, age: s.age, shown: TA_STORE.beltOf(s), g: [p.grade_forms, p.grade_defense, p.grade_sparring, p.grade_breaking].join(''), notes: p.notes, fee: p.fee_done, grp: !!p.group_id }; }""", ken)
check(st['n'] == 4 and st['belt'] == 'Blue' and st['age'] == 9, f'no duplicates; file values refreshed {st["n"]} {st["belt"]} {st["age"]}')
check(st['shown'] == 'Black' and st['g'] == 'ABCA' and st['notes'].startswith('Strong cuts') and st['fee'] and st['grp'], f'sash override, grades, notes, fee, group all kept {st}')
# ---------- review ----------
pg.goto(U + '#/review'); pg.wait_for_selector('[data-cluster="key"]')
kl = pg.eval_on_selector('[data-cluster="key"]', "c => [...c.querySelectorAll('.sc-label')].map(e => e.textContent)")
check(kl == ['Form', 'Gyukkum/Partner Defenses', 'Sparring', 'Dynamic Cut'], 'review key cluster uses the Kumdo aspects')
check(pg.locator('.toolbar select').count() == 1, 'review: no time filter')
check('1A / 0B / 0C' in pg.locator('[data-cluster="key"] .sc-counts').first.text_content(), 'key cluster counts Kenji\'s Form A')
pg.locator(f'[data-cluster="{gid}"] .cl-head').click(); pg.wait_for_selector(f'[data-cluster="{gid}"] .rstu')
pg.locator('[data-cluster="key"] .cl-head').click(); pg.wait_for_selector('.rollup')
check(pg.locator('.rollup th:has-text("Time")').count() == 0, 'rollup has no Time column')
pg.evaluate('window.scrollTo(0,0)'); pg.wait_for_timeout(300); pg.screenshot(path=OUT + 'kumdo-review-desktop.png', full_page=True)
b.close()
# ---------- phone ----------
b, pg = signin('owner', w=390, h=844); watch(pg)
pg.goto(U); pg.wait_for_selector('.row[data-id]'); check(pg.evaluate('document.documentElement.scrollWidth <= window.innerWidth + 1'), 'phone: students tab fits'); pg.screenshot(path=OUT + 'kumdo-overview-phone.png')
pg.goto(U + '#/groups/' + gid); pg.wait_for_selector('.card'); c = pg.locator(f'.card[data-id="{ids["Zz Mina"]}"]'); c.scroll_into_view_if_needed()
c.locator('.grade-row').nth(3).locator('.gB').click(); waitsaved(pg); check(pg.evaluate("(id) => TA_STORE.progressOf(id).grade_breaking", ids['Zz Mina']) == 'B', 'phone: Dynamic Cut grade tap works')
pg.goto(U + '#/groups/' + gid); pg.wait_for_selector('.card'); pg.wait_for_timeout(300); pg.screenshot(path=OUT + 'kumdo-board-phone.png')
pg.goto(U + '#/review'); pg.wait_for_selector('[data-cluster="key"]'); pg.locator('[data-cluster="key"]').screenshot(path=OUT + 'kumdo-review-key-phone.png')
b.close()
# ---------- head instructors ----------
for who in ('head_hoo', 'head_inv'):
    b, pg = signin(who); watch(pg)
    ok = pg.locator('.tabs').count() == 1 and pg.evaluate('TA_STORE.state.students.length') == 4
    if ok:
        pg.goto(U + '#/groups/' + gid); pg.wait_for_selector('.card'); c = pg.locator(f'.card[data-id="{ids["Zz Theo"]}"]')
        c.locator('.grade-row').nth(1).locator('.gA').click(); waitsaved(pg)
        ok = pg.evaluate("(id) => TA_STORE.progressOf(id).grade_defense", ids['Zz Theo']) == 'A'
        c.locator('.grade-row').nth(1).locator('.gA').click(); waitsaved(pg)
        pg.goto(U + '#/groups/' + gid); pg.wait_for_selector('.card'); pg.locator('.card').first.locator('button:has-text("Details")').click(); pg.wait_for_selector('#note-box')
        ro = pg.locator('#note-box').get_attribute('readonly')
    check(ok, f'{who}: signs in to Kumdo and can grade')
    b.close()
# Hoover head: refused on the Inverness TKD app, and cannot read Inverness rows
b, pg = signin('head_hoo', url_for('Inverness'))
check(pg.locator('.tabs').count() == 0 and 'does not have access' in pg.text_content('.auth'), 'Hoover head is refused on the Inverness TKD app')
b.close()
b, pg = signin('head_hoo')
n = pg.evaluate("async () => { const a = await TA_STORE.sb.from('testing_students').select('id', { count: 'exact', head: true }).eq('school', 'Inverness'); const k = await TA_STORE.sb.from('testing_students').select('id', { count: 'exact', head: true }).eq('school', 'Kumdo'); return [a.count, k.count]; }")
check(n[0] == 0 and n[1] == 4, f'Hoover head reads 0 Inverness rows, 4 Kumdo rows {n}')
b.close()
b, pg = signin('head_inv', url_for('Hoover'))
check(pg.locator('.tabs').count() == 0 and 'does not have access' in pg.text_content('.auth'), 'Inverness head is refused on the Hoover TKD app')
b.close()
# admin with no school: refused
b, pg = signin('other')
check(pg.locator('.tabs').count() == 0 and 'does not have access to the Kumdo' in pg.text_content('.auth'), 'administrator is refused on Kumdo')
pg.screenshot(path=OUT + 'kumdo-admin-refused.png'); b.close()
# ---------- TKD apps still TKD ----------
b, pg = signin('head_hoo', url_for('Hoover'))
t = pg.evaluate("() => [...document.querySelectorAll('nav.tabs a.tab')].map(a => a.firstChild.textContent.trim())")
check(t[:2] == ['4 PM', '5 PM'] and pg.evaluate('TA_STORE.state.students.length') == 45 and 'Belt Testing · Hoover' in pg.text_content('.topbar'), f'Hoover TKD app unchanged: time tabs, 45 students')
pg.goto(url_for('Hoover') + '#/review'); pg.wait_for_selector('[data-cluster="key"]')
check(pg.eval_on_selector('[data-cluster="key"]', "c => c.querySelector('.sc-label').textContent") == 'Forms', 'Hoover review still uses Forms / Self-Defense / ...')
b.close()
check(not errs, f'no console errors {errs[:3]}')
json.dump({'gid': gid}, open('/tmp/kumdo_ids.json', 'w'))
summary()
