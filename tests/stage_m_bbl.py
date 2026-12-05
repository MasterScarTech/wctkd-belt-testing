#!/usr/bin/env python3
"""Stage M: the shared Black Belt Level testing app (bbl-testing). Temporary logins only.
Imports the two real sign-up exports (data/inverness-bbl.csv, data/hoover-bbl.csv: gitignored, never committed) into the
active day "September 25, 2026" through the app's Import tab as the (temporary) owner, the same path the owner uses.
All grading / editing is done on fake "Zz * Testonly" students from data/bbl-fixture-*.csv, which are deleted afterwards (SQL)."""
import sys, json, re, os; sys.path.insert(0, __file__.rsplit('/', 1)[0])
from lib import *
OUT = '/path/to/project/screenshots/bbl/'; U = url_for('BBL'); PW = sync_playwright().start(); os.makedirs(OUT, exist_ok=True)
D = '/path/to/project/data/'
INV, HOO = D + 'inverness-bbl.csv', D + 'hoover-bbl.csv'
FX1, FX2, FX3 = D + 'bbl-fixture-inv.csv', D + 'bbl-fixture-hoo.csv', D + 'bbl-fixture-inv-v2.csv'
DAY = 'September 25, 2026'
GL = ['Forms', 'Striking/Self-defense', 'Sparring', 'Breaking']
def waitsaved(pg): pg.wait_for_function("() => { const s = document.querySelector('#sync'); return s && s.classList.contains('saved'); }", timeout=30000)
def signin(who, url=U, w=1360, h=900, tries=2):
    for t in range(tries):
        try: return _signin(who, url, w, h)
        except Exception as e:
            print('   sign-in retry:', str(e).splitlines()[0])
            try: _last[0].close()
            except Exception: pass
    return _signin(who, url, w, h)
_last = [None]
def _signin(who, url, w, h):
    b, ctx, pg = launch(PW, w, h); _last[0] = b; pg.on('dialog', lambda d: d.accept()); c = creds(who); pg.goto(url); pg.wait_for_selector('#login-email'); token_ready(pg)
    pg.fill('#login-email', c['email']); pg.fill('#login-password', c['password']); pg.click('#login-submit')
    pg.wait_for_function("() => document.querySelector('.tabs') || /does not have access|not right|finish/.test((document.querySelector('main.auth') || {}).textContent || '')", timeout=30000)
    if pg.locator('.tabs').count(): pg.wait_for_function('() => TA_STORE.state.loaded')
    return b, pg
errs = []
def watch(pg): pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' and 'transparent' not in m.text and 'data:,' not in m.text and 'cloudflare' not in m.text else None)
names = lambda pg: pg.evaluate("() => [...document.querySelectorAll('.row[data-id] .name')].map(e => e.textContent)")
zz = lambda pg: [n for n in names(pg) if n.startswith('Zz ')]
ID = lambda pg, first: pg.evaluate("(f) => (TA_STORE.state.students.find(s => s.first_name === f && s.last_name === 'Testonly') || {}).id", first)
def imp(pg, path, home=None, expect=None):
    pg.goto(U + '#/import'); pg.wait_for_selector('#csv-file'); pg.set_input_files('#csv-file', path); pg.wait_for_selector('#do-import')
    det = pg.input_value('#imp-home'); pv = pg.text_content('.preview')
    if home is not None: pg.select_option('#imp-home', home)
    pg.click('#do-import'); pg.wait_for_selector('.result', timeout=60000); pg.wait_for_function('() => TA_STORE.state.loaded')
    return det, pv, pg.text_content('.result')
def tab(pg, key): pg.goto(U + '#/slot/' + key); pg.wait_for_selector('.page-head'); pg.wait_for_timeout(200)

# ================= owner =================
b, pg = signin('owner'); watch(pg)
check(pg.title() == 'Black Belt Level Testing · World Class Tae Kwon Do' and 'Black Belt Level Testing' in pg.text_content('.topbar'), f'title / top bar: {pg.title()}')
if not pg.evaluate('!!TA_STORE.state.day'):
    pg.goto(U + '#/days'); pg.wait_for_selector('#nd-create'); pg.fill('#nd-name', DAY)
    if pg.locator('#nd-date').count(): pg.fill('#nd-date', '2026-09-25')
    pg.click('#nd-create'); pg.wait_for_function(f'() => TA_STORE.state.day && TA_STORE.state.day.name === "{DAY}"')
check(pg.evaluate('TA_STORE.state.day.name') == DAY and pg.evaluate('TA_STORE.state.day.school') == 'BBL', f'active BBL testing day "{DAY}"')
tabs = pg.evaluate("() => [...document.querySelectorAll('nav.tabs a.tab')].map(a => a.firstChild.textContent.trim())")
check(tabs[:7] == ['4:00 pm', '4:45 pm', '5:30 pm', '6:15 pm', '7:00 pm', '7:45 pm', 'No time'] and tabs[7:] == ['Testing Groups', 'Instructor Review', 'Import', 'Testing Days'], f'six time tabs + No time: {tabs}')

# ---------- real import (both header layouts) ----------
n0 = pg.evaluate('TA_STORE.state.students.filter(s => s.last_name !== "Testonly").length')
if n0 == 0:
    det, pv, r = imp(pg, INV); check(det == 'Inverness' and '79 rows' in pv and '79 unique' in pv, f'Inverness export: school auto-detected ({det}); 79 rows, 79 unique')
    check(re.search(r'79\s*added', r), 'Inverness import: 79 added')
    det, pv, r = imp(pg, HOO); check(det == 'Hoover' and '39 rows' in pv and '39 unique' in pv, f'Hoover export (other header layout): school auto-detected ({det}); 39 rows, 39 unique')
    check(re.search(r'39\s*added', r), 'Hoover import: 39 added')
else:
    check(n0 == 118, f'real rosters already imported ({n0})')
det, pv, r = imp(pg, INV); check(re.search(r'0\s*added', r) and re.search(r'0\s*updated', r), 'Inverness re-import: 0 added, 0 updated (no duplicates)')
real = pg.evaluate("""() => { const r = TA_STORE.state.students.filter(s => s.last_name !== 'Testonly'); const by = (f) => r.reduce((m, s) => (m[f(s)] = (m[f(s)] || 0) + 1, m), {});
  return { n: r.length, home: by(s => s.home_school), slot: by(s => s.slot || 'none'), fee: r.filter(s => s.fee_method).length, goal: r.filter(s => s.goal).length,
    feeDone: r.filter(s => TA_STORE.progressOf(s.id).fee_done).length, unknown: r.filter(s => !TA_BELTS.beltInfo(s.belt).known).length,
    noAge: r.filter(s => s.age == null).length }; }""")
print('   real:', json.dumps(real))
check(real['n'] == 118 and real['home'] == {'Inverness': 79, 'Hoover': 39}, 'live: 118 students, 79 Inverness + 39 Hoover')
check(real['slot'].get('none') == 11, f'11 students with no time kept (6 + 5) {real["slot"]}')
check(real['fee'] == 118 and real['goal'] == 118 and real['feeDone'] == 0, 'payment text + reflection stored for all; no fee box auto-checked')
check(real['unknown'] == 0 and real['noAge'] == 3, 'every level recognised; the 3 ages given as "Yes" / blank stored as no age')

# ---------- fixtures ----------
det, pv, r = imp(pg, FX1); check(det == 'Inverness' and '5 rows' in pv and '4 unique' in pv and re.search(r'4\s*added', r), 'fixture (Inverness layout): repeat sign-up (same name + email, other case) merged; 4 added')
before = pg.evaluate('TA_STORE.state.students.length')
pg.goto(U + '#/import'); pg.set_input_files('#csv-file', FX2); pg.wait_for_selector('#do-import'); pg.select_option('#imp-home', ''); pg.click('#do-import'); pg.wait_for_timeout(1500)
check(pg.locator('.result').count() == 0 and pg.evaluate('TA_STORE.state.students.length') == before, 'import is blocked until a school is chosen')
pg.select_option('#imp-home', 'Hoover'); pg.click('#do-import'); pg.wait_for_selector('.result'); pg.wait_for_function('() => TA_STORE.state.loaded')
check(re.search(r'3\s*added', pg.text_content('.result')), 'fixture (Hoover layout, picker): 3 added (shared family email = separate students)')
fx = pg.evaluate("() => Object.fromEntries(TA_STORE.state.students.filter(s => s.last_name === 'Testonly').map(s => [s.first_name, [s.home_school, s.slot, s.belt, s.age, s.fee_method, s.goal]]))")
check(fx['Zz Gus'][3] is None and fx['Zz Gus'][2] == '1st Dan Level 1 - White Tip' and fx['Zz Cara'][2] == '2nd Dan Level 7 - Black & White Tips' and fx['Zz Ben'][2] == '1st Dan Level 0 - No Tip', 'level text tidied to the official labels ("and", Tip/Tips, missing dash)')
check(fx['Zz Ben'][1] == '' and fx['Zz Fay'][1] == '' and fx['Zz Eli'][1] == 'b445' and fx['Zz Cara'][1] == 'b700' and fx['Zz Eli'][0] == 'Hoover' and fx['Zz Ava'][0] == 'Inverness', 'times + school mapped (blank / "unable" = no time)')
ids = {k: ID(pg, k) for k in ('Zz Ava', 'Zz Ben', 'Zz Dev', 'Zz Eli', 'Zz Fay', 'Zz Cara')}

# ---------- levels: canonical sort, swatches ----------
ok = True
for key in ('b400', 'b445', 'b530', 'b615', 'b700', 'b745', 'none'):
    tab(pg, key)
    seq = pg.evaluate("() => [...document.querySelectorAll('.row[data-id]')].map(r => { const s = TA_STORE.state.students.find(x => x.id === r.dataset.id); return [TA_BELTS.beltInfo(TA_STORE.beltOf(s)).rank, s.age == null ? 999 : s.age]; })")
    good = all(seq[i] <= seq[i + 1] for i in range(len(seq) - 1)); ok = ok and good
    if not good: print('   unsorted', key, seq)
check(ok, 'every time tab sorted lowest level first, then youngest')
tab(pg, 'b400'); check(zz(pg) == ['Zz Dev Testonly', 'Zz Ava Testonly'], f'4:00 tab: Level 0 before Level 3 {zz(pg)}')
row = pg.locator(f'.row[data-id="{ids["Zz Ava"]}"]')
check('Inverness' in row.locator('.home-tag').text_content() and 'Paid online with card' in row.text_content(), 'row shows home school tag + payment text')
check(pg.locator('.cell.size').count() == 0 and pg.locator('.row[data-id] .time-select').count() > 0, 'no belt-size column; time control on each row')
pg.evaluate('window.scrollTo(0,0)'); pg.screenshot(path=OUT + 'bbl-overview-both-schools.png')
tab(pg, 'b745'); pg.screenshot(path=OUT + 'bbl-levels-tips.png')
row.locator('.namebtn').click() if False else None
tab(pg, 'b400'); pg.locator(f'.row[data-id="{ids["Zz Ava"]}"] .namebtn').click(); pg.wait_for_selector(f'.row[data-id="{ids["Zz Ava"]}"] .belt-select')
opts = pg.eval_on_selector(f'.row[data-id="{ids["Zz Ava"]}"] .belt-select', "s => [...s.options].map(o => o.value).filter(Boolean)")
check(len(opts) == 43 and opts[0] == '1st Dan Level 0 - No Tip' and opts[-1] == '4th Dan Level 12 - Black & Black Tips', f'level dropdown: 43 levels in order ({len(opts)})')
d = pg.locator(f'.row[data-id="{ids["Zz Ava"]}"] .detail').text_content()
check('Reflection' in d and 'Ava practiced hard' in d, 'details show the reflection labelled "Reflection"')
pg.locator(f'.row[data-id="{ids["Zz Ava"]}"] .belt-select').select_option('2nd Dan Level 9 - Black & Green Tips'); waitsaved(pg)
row = pg.locator(f'.row[data-id="{ids["Zz Ava"]}"]')
check(row.locator('.edited-tag').count() == 1 and zz(pg)[-1] == 'Zz Ava Testonly', 'level edit shows EDITED and re-sorts')
pg.screenshot(path=OUT + 'bbl-level-edit.png')
# ---------- unscheduled ----------
tab(pg, 'none'); nz = zz(pg)
check('Zz Ben Testonly' in nz and 'Zz Fay Testonly' in nz and pg.locator('.row[data-id]').count() == 13, f'No time tab lists the 11 real + 2 test unscheduled students ({pg.locator(".row[data-id]").count()})')
pg.evaluate('window.scrollTo(0,0)'); pg.screenshot(path=OUT + 'bbl-unscheduled.png')
pg.locator(f'.row[data-id="{ids["Zz Ben"]}"] .time-select').select_option('b400'); waitsaved(pg)
tab(pg, 'b400'); check(zz(pg)[0] == 'Zz Ben Testonly', f'unscheduled student assigned to 4:00; youngest Level 0 first {zz(pg)}')
# ---------- school filter ----------
tab(pg, 'b445'); pg.select_option('#home-filter', 'Hoover'); pg.wait_for_timeout(300)
homes = pg.evaluate("() => [...document.querySelectorAll('.row[data-id]')].map(r => TA_STORE.state.students.find(x => x.id === r.dataset.id).home_school)")
check(homes and set(homes) == {'Hoover'} and 'Zz Eli Testonly' in zz(pg), f'school filter: Hoover only ({len(homes)})')
pg.screenshot(path=OUT + 'bbl-school-filter.png')
pg.select_option('#home-filter', 'Inverness'); pg.wait_for_timeout(300)
homes = pg.evaluate("() => [...document.querySelectorAll('.row[data-id]')].map(r => TA_STORE.state.students.find(x => x.id === r.dataset.id).home_school)")
check(set(homes) == {'Inverness'}, 'school filter: Inverness only'); pg.select_option('#home-filter', '')
# ---------- add student ----------
pg.click('#add-student'); pg.wait_for_selector('#sf-first')
check(pg.locator('#sf-home').count() == 1 and pg.locator('#sf-slot').count() == 1 and pg.locator('#sf-size').count() == 0, 'add-student form: school + level + time, no belt size')
n1 = pg.evaluate('TA_STORE.state.students.length')
pg.fill('#sf-first', 'Zz Manual'); pg.fill('#sf-last', 'Testonly'); pg.select_option('#sf-belt', '1st Dan Level 2 - Yellow Tip'); pg.select_option('#sf-slot', 'b530'); pg.fill('#sf-age', '10')
pg.click('#sf-save'); pg.wait_for_timeout(1200)
check(pg.evaluate('TA_STORE.state.students.length') == n1 and pg.locator('#sf-first').count() == 1, 'add student refused without a school')
pg.select_option('#sf-home', 'Hoover'); pg.click('#sf-save'); pg.wait_for_function(f'() => TA_STORE.state.students.length === {n1 + 1}')
m = pg.evaluate("() => { const s = TA_STORE.state.students.find(s => s.first_name === 'Zz Manual'); return [s.home_school, s.slot, s.belt, s.manual]; }")
check(m == ['Hoover', 'b530', '1st Dan Level 2 - Yellow Tip', True], f'added by hand with school / level / time {m}')
# ---------- group, board, grades ----------
tab(pg, 'b400')
for k in ('Zz Ben', 'Zz Dev', 'Zz Ava'): pg.locator(f'.row[data-id="{ids[k]}"] label.cell.check input').check()
pg.select_option('#group-pick', '__new'); gname = pg.input_value('#new-group-name'); pg.fill('#new-group-name', 'Zz 4:00 test group'); pg.click('#add-to-group'); pg.wait_for_selector('.group-tag'); waitsaved(pg)
gid = pg.evaluate("() => TA_STORE.state.groups.find(g => g.name === 'Zz 4:00 test group').id")
pg.goto(U + '#/groups/' + gid); pg.wait_for_selector('.card')
labels = pg.eval_on_selector(f'.card[data-id="{ids["Zz Ava"]}"]', "c => [...c.querySelectorAll('.grade-label')].map(e => e.textContent)")
check(labels == GL, f'block grade labels {labels}')
c = pg.locator(f'.card[data-id="{ids["Zz Ava"]}"]')
check(c.locator('.home-tag').count() == 1 and c.locator('.time-select').count() == 1 and c.locator('input.fee-check').count() == 1, 'block: school tag, time control, fee box')
for i, g in enumerate('ABCA'): c.locator('.grade-row').nth(i).locator('.g' + g).click()
c.locator('input.fee-check').check(); waitsaved(pg)
pr = pg.evaluate("(id) => { const p = TA_STORE.progressOf(id); return [p.grade_forms, p.grade_defense, p.grade_sparring, p.grade_breaking, p.fee_done]; }", ids['Zz Ava'])
check(pr == ['A', 'B', 'C', 'A', True], f'four grades + fee saved {pr}')
for size, w in (('s', 224), ('l', 320)):
    pg.select_option('#board-size', size); pg.wait_for_selector(f'.board.size-{size} .card'); waitsaved(pg)
    check(abs(pg.locator('.card').first.bounding_box()['width'] - w) < 2, f'block size {size}')
pg.select_option('#board-size', 'm'); waitsaved(pg); pg.evaluate('window.scrollTo(0,0)'); pg.wait_for_timeout(300); pg.screenshot(path=OUT + 'bbl-grades-board.png')
c.locator('button:has-text("Details")').click(); pg.wait_for_selector('#note-box')
sh = pg.text_content('.sheet'); check(all(x in sh for x in GL) and 'Reflection' in sh and 'Inverness' in sh and 'Paid online with card' in sh, 'details sheet: BBL grades, reflection, school, payment')
pg.fill('#note-box', 'Zz note: strong forms.'); pg.wait_for_selector('.note-status:has-text("Saved")'); waitsaved(pg)
pg.screenshot(path=OUT + 'bbl-details-sheet.png'); pg.keyboard.press('Escape')
# ---------- re-import keeps progress ----------
det, pv, r = imp(pg, FX3); check(re.search(r'0\s*added', r) and re.search(r'2\s*updated', r), f'fixture re-import: 0 added, 2 updated (Ava new level/age/time; Ben email case) [{" ".join(r.split())[:120]}]')
st = pg.evaluate("""(id) => { const s = TA_STORE.state.students.find(x => x.id === id), p = TA_STORE.progressOf(id);
  return { n: TA_STORE.state.students.filter(s => s.last_name === 'Testonly').length, belt: s.belt, age: s.age, shown: TA_STORE.beltOf(s), g: [p.grade_forms, p.grade_defense, p.grade_sparring, p.grade_breaking].join(''), notes: p.notes, fee: p.fee_done, grp: !!p.group_id, goal: s.goal }; }""", ids['Zz Ava'])
check(st['n'] == 8 and st['belt'] == '1st Dan Level 4 - Blue Tip' and st['age'] == 13 and 'updated' in st['goal'], f'no duplicates; file values refreshed {st}')
check(st['shown'] == '2nd Dan Level 9 - Black & Green Tips' and st['g'] == 'ABCA' and st['notes'].startswith('Zz note') and st['fee'] and st['grp'], 'level override (EDITED), grades, notes, fee, group kept')
check(pg.evaluate("(id) => TA_STORE.slotOf(TA_STORE.state.students.find(x => x.id === id))", ids['Zz Ben']) == 'b400', 'time assigned in the app kept after re-import')
# ---------- review ----------
pg.goto(U + '#/review'); pg.wait_for_selector('[data-cluster="key"]')
kl = pg.eval_on_selector('[data-cluster="key"]', "c => [...c.querySelectorAll('.sc-label')].map(e => e.textContent)")
check(kl == GL, f'review key cluster uses the BBL aspects {kl}')
pg.locator(f'[data-cluster="{gid}"] .cl-head').click(); pg.wait_for_selector(f'[data-cluster="{gid}"] .rstu')
check(pg.locator(f'[data-cluster="{gid}"] .rstu .home-tag').count() == 3, 'review rows show the school')
pg.select_option('#home-filter', 'Hoover'); pg.wait_for_timeout(300)
check(pg.locator(f'[data-cluster="{gid}"]').count() == 0 or pg.locator(f'[data-cluster="{gid}"] .rstu').count() == 0, 'review school filter hides the Inverness-only group')
pg.select_option('#home-filter', ''); pg.wait_for_timeout(300)
pg.locator('[data-cluster="key"] .cl-head').click(); pg.wait_for_selector('.rollup')
pg.evaluate('window.scrollTo(0,0)'); pg.wait_for_timeout(300); pg.screenshot(path=OUT + 'bbl-review.png', full_page=True)
b.close()
# ---------- Kumdo still Kumdo ----------
b, pg = signin('owner', url_for('Kumdo'))
t = pg.evaluate("() => [...document.querySelectorAll('nav.tabs a.tab')].map(a => a.firstChild.textContent.trim())")
check(t[0] == 'Students' and pg.locator('.time-select').count() == 0 and pg.locator('.cell.timecell').count() == 0 and pg.evaluate('TA_STORE.state.students.length') == 0, f'Kumdo: no time tabs / column, 0 students {t}')
b.close()
# ================= heads, admin =================
for who in ('head_hoo', 'head_inv'):
    b, pg = signin(who); watch(pg); ok = pg.locator('.tabs').count() == 1 and pg.evaluate('TA_STORE.state.students.length') == 126
    if ok:
        pg.goto(U + '#/groups/' + gid); pg.wait_for_selector('.card'); c = pg.locator(f'.card[data-id="{ids["Zz Dev"]}"]')
        c.locator('.grade-row').nth(2).locator('.gB').click(); waitsaved(pg); ok = pg.evaluate("(id) => TA_STORE.progressOf(id).grade_sparring", ids['Zz Dev']) == 'B'
        c.locator('.grade-row').nth(2).locator('.gB').click(); waitsaved(pg)
    check(ok, f'{who}: opens BBL (both schools) and can grade')
    b.close()
b, pg = signin('other'); check(pg.locator('.tabs').count() == 0 and 'does not have access to the Black Belt Level Testing' in pg.text_content('.auth'), 'administrator is refused on BBL')
pg.screenshot(path=OUT + 'bbl-admin-refused.png'); b.close()
b, pg = signin('head_hoo', url_for('Inverness')); check(pg.locator('.tabs').count() == 0 and 'does not have access' in pg.text_content('.auth'), 'Hoover head still refused on the Inverness TKD app'); b.close()
b, pg = signin('head_inv', url_for('Hoover')); check(pg.locator('.tabs').count() == 0 and 'does not have access' in pg.text_content('.auth'), 'Inverness head still refused on the Hoover TKD app'); b.close()
b, pg = signin('head_hoo', url_for('Kumdo')); check(pg.locator('.tabs').count() == 1, 'Hoover head still opens Kumdo')
n = pg.evaluate("async () => { const q = (s) => TA_STORE.sb.from('testing_students').select('id', { count: 'exact', head: true }).eq('school', s); return [(await q('Inverness')).count, (await q('BBL')).count]; }")
check(n == [0, 126], f'Hoover head reads 0 Inverness TKD rows, all 126 BBL rows {n}'); b.close()
b, pg = signin('head_hoo', url_for('Hoover'))
t = pg.evaluate("() => [...document.querySelectorAll('nav.tabs a.tab')].map(a => a.firstChild.textContent.trim())")
check(t[:2] == ['4 PM', '5 PM'] and pg.evaluate('TA_STORE.state.students.length') == 45 and 'Belt Testing · Hoover' in pg.text_content('.topbar') and pg.locator('.home-tag').count() == 0, 'Hoover TKD app unchanged (time tabs, 45 students, no school tags)')
pg.goto(url_for('Hoover') + '#/review'); pg.wait_for_selector('[data-cluster="key"]')
check(pg.eval_on_selector('[data-cluster="key"]', "c => c.querySelector('.sc-label').textContent") == 'Forms' and pg.locator('#home-filter').count() == 0, 'Hoover TKD review unchanged'); b.close()
check(not errs, f'no console errors {errs[:3]}')
json.dump({'gid': gid}, open('/tmp/bbl_ids.json', 'w'))
summary()
