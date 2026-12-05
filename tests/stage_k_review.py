#!/usr/bin/env python3
"""Stage K: Instructor Review clusters. Temporary students/groups on HOOVER (make-up time, "Zz Temp*"), removed at the end."""
import sys, json, re; sys.path.insert(0, __file__.rsplit('/', 1)[0])
from lib import *
OUT = '/path/to/project/screenshots/'; U = url_for('Hoover'); PW = sync_playwright().start()
def waitsaved(pg): pg.wait_for_function("() => { const s = document.querySelector('#sync'); return s && s.classList.contains('saved'); }", timeout=30000)
def signin(who, school='Hoover', w=1280, h=900):
    b, ctx, pg = launch(PW, w, h); pg.on('dialog', lambda d: d.accept()); c = creds(who); pg.goto(url_for(school)); pg.wait_for_selector('#login-email'); token_ready(pg)
    pg.fill('#login-email', c['email']); pg.fill('#login-password', c['password']); pg.click('#login-submit'); pg.wait_for_selector('.tabs', timeout=30000); pg.wait_for_function('() => TA_STORE.state.loaded')
    return b, pg
CLEAN = """async () => { for (const s of TA_STORE.state.students.filter(s => s.last_name === 'Testonly' && s.first_name.startsWith('Zz '))) await TA_STORE.deleteStudent(s.id);
  for (const g of TA_STORE.state.groups.filter(g => g.name.startsWith('Zz Temp'))) await TA_STORE.deleteGroup(g.id); await TA_STORE.load(); return [TA_STORE.state.students.length, TA_STORE.state.groups.length]; }"""
DATA = [  # first, group, forms, defense, sparring, breaking, note
 ('Zz Amy', 'A', 'A', 'A', 'B', 'A', 'Great focus on forms. Needs to keep hands up while sparring.'),
 ('Zz Ben', 'A', 'A', 'B', 'B', 'C', 'Board break took three tries; good power once set.'),
 ('Zz Cal', 'A', 'B', 'B', 'C', 'A', ''),
 ('Zz Dee', 'A', 'A', None, None, None, 'Arrived late, still finishing.'),
 ('Zz Eli', 'A', None, None, None, None, ''),
 ('Zz Fay', 'B', 'C', 'C', 'B', 'B', 'Nervous but improving.'),
 ('Zz Gus', 'B', 'B', 'A', 'A', 'A', ''),
 ('Zz Hal', 'B', 'A', 'A', 'A', 'A', 'Ready for next belt.'),
 ('Zz Ivy', None, 'A', None, None, None, 'Make-up only, solo.'),
]
EXP = {  # aspect -> (A, B, C, ungraded, avg)
 'Zz Temp A': {'Forms': (3, 1, 0, 1, 'A'), 'Self-Defense': (1, 2, 0, 2, 'B'), 'Sparring': (0, 2, 1, 2, 'B'), 'Board Breaking': (2, 0, 1, 2, 'B')},
 'Zz Temp B': {'Forms': (1, 1, 1, 0, 'B'), 'Self-Defense': (2, 0, 1, 0, 'B'), 'Sparring': (2, 1, 0, 0, 'A'), 'Board Breaking': (2, 1, 0, 0, 'A')},
 'key':       {'Forms': (4, 2, 1, 1, 'A'), 'Self-Defense': (3, 2, 1, 2, 'B'), 'Sparring': (2, 3, 1, 2, 'B'), 'Board Breaking': (4, 1, 1, 2, 'A')},
}
EXP['key']['Forms'] = (4, 2, 1, 1, 'B')   # (3*4+2*2+1)/7 = 2.43 -> B
def scores(pg, cid):
    rows = pg.evaluate("""(cid) => [...document.querySelector(`[data-cluster="${cid}"]`).querySelectorAll('.cl-scores .sc-row')].map(r => [r.querySelector('.sc-label').textContent, r.querySelector('.sc-counts').textContent, (r.querySelector('.avgchip') || {}).textContent || ''])""", cid)
    out = {}
    for label, counts, avg in rows:
        m = re.match(r'(\d+)A / (\d+)B / (\d+)C(?: · (\d+) ungraded)?', counts); out[label] = (int(m[1]), int(m[2]), int(m[3]), int(m[4] or 0), avg)
    return out

# ---------- setup (temp owner) ----------
b, pg = signin('owner'); pg.evaluate(CLEAN); n0 = pg.evaluate('TA_STORE.state.students.length'); print('   real Hoover students:', n0)
ids = pg.evaluate("""async (data) => { const S = TA_STORE, ids = {};
  const ga = await S.createGroup('Zz Temp A', 'makeup'), gb = await S.createGroup('Zz Temp B', 'makeup');
  for (const [f, g, a, d, sp, br, note] of data) {
    const s = await S.saveStudent(null, { first: f, last: 'Testonly', belt: 'Yellow', age: '9', slot: 'makeup' }); ids[f] = s.id;
    S.setProgress(s.id, { group_id: g === 'A' ? ga.id : g === 'B' ? gb.id : null, grade_forms: a, grade_defense: d, grade_sparring: sp, grade_breaking: br, notes: note });
  }
  await S.flush(); await S.load(); return { ids, ga: ga.id, gb: gb.id }; }""", DATA)
waitsaved(pg); check(len(ids['ids']) == 9, 'temp data: 9 make-up students, 2 temp groups, 1 ungrouped')
b.close()

# ---------- review as the Hoover head instructor ----------
b, pg = signin('head_hoo'); writes = []
pg.on('request', lambda r: writes.append(r.method + ' ' + r.url) if '/rest/v1/' in r.url and r.method in ('POST', 'PATCH', 'DELETE', 'PUT') else None)
pg.goto(U + '#/review'); pg.wait_for_selector('[data-cluster="key"]')
check(pg.locator('section.cluster').first.get_attribute('data-cluster') == 'key', 'key cluster is first on the tab')
# all times: key totals = sum of every group cluster (ungrouped excluded)
allok = pg.evaluate("""() => { const parse = (el) => [...el.querySelectorAll('.sc-counts')].map(c => (c.textContent.match(/\\d+/g) || []).map(Number));
  const key = parse(document.querySelector('[data-cluster="key"]'));
  const grp = [...document.querySelectorAll('section.cluster.grp')].map(parse);
  const sum = key.map((row, i) => row.map((_, j) => grp.reduce((t, g) => t + (g[i][j] || 0), 0)));
  return JSON.stringify(key.map(r => r.slice(0, 3))) === JSON.stringify(sum.map(r => r.slice(0, 3))); }""")
check(allok, 'All times: key cluster A/B/C counts = sum of all group clusters')
check(pg.locator('section.cluster.ungrp').count() >= 1 and 'not in the totals' in pg.locator('section.cluster.ungrp').first.inner_text(), 'Ungrouped cluster shown and labelled as not in totals')
# Make-up only (temp data only)
pg.locator('.toolbar select').nth(0).select_option('makeup'); pg.wait_for_selector(f'[data-cluster="{ids["ga"]}"]')
for name, cid in (('Zz Temp A', ids['ga']), ('Zz Temp B', ids['gb']), ('key', 'key')):
    got = scores(pg, cid); check(got == EXP[name], f'{name}: scores {got if got != EXP[name] else "match"}')
ug = pg.locator('[data-cluster="u:makeup"]'); check(ug.count() == 1 and '1 student' in ug.inner_text() and 'Zz Ivy' not in pg.locator('[data-cluster="key"]').inner_text(), 'Ivy (ungrouped) has her own cluster and is not in the key totals')
ka = pg.locator(f'[data-cluster="{ids["ga"]}"] .cl-notes').inner_text()
check('3 of 5 students have notes' in ka and 'Amy: Great focus on forms.' in ka and 'Ben:' in ka and 'Dee:' in ka and 'Cal' not in ka, f'group notes summary: {ka!r}')
kk = pg.locator('[data-cluster="key"] .cl-notes').inner_text(); check('5 of 8 students have notes' in kk, f'key notes summary counts groups only: {kk.splitlines()[0]!r}')
pg.wait_for_timeout(300)
pg.locator('[data-cluster="key"]').screenshot(path=OUT + 'review-key-cluster-desktop.png')
pg.locator(f'[data-cluster="{ids["ga"]}"]').screenshot(path=OUT + 'review-group-cluster-collapsed-desktop.png')
check(pg.locator('.cl-body').count() == 0, 'clusters start collapsed')
# expand a group
pg.locator(f'[data-cluster="{ids["ga"]}"] .cl-head').click(); pg.wait_for_selector(f'[data-cluster="{ids["ga"]}"] .rstu')
body = pg.locator(f'[data-cluster="{ids["ga"]}"] .cl-body')
check(body.locator('.rstu').count() == 5 and 'Great focus on forms. Needs to keep hands up while sparring.' in body.inner_text() and body.locator('.pill').count() == 20, 'expanded group: 5 students, 4 grades each, full notes')
check('Fee not marked' in body.inner_text() and body.locator('.belt').count() >= 5, 'expanded rows keep belt + fee line')
pg.wait_for_timeout(300); pg.locator(f'[data-cluster="{ids["ga"]}"]').screenshot(path=OUT + 'review-group-cluster-expanded-desktop.png')
# expand key: rollup by group, link opens group B
pg.locator('[data-cluster="key"] .cl-head').click(); pg.wait_for_selector('.rollup')
check(pg.locator('.rollup tbody tr').count() == 2, 'key expanded: rollup table, one row per group')
pg.wait_for_timeout(300); pg.locator('[data-cluster="key"]').screenshot(path=OUT + 'review-key-cluster-expanded-desktop.png')
pg.locator('.rollup .linkbtn:has-text("Zz Temp B")').click(); pg.wait_for_selector(f'[data-cluster="{ids["gb"]}"] .rstu')
check(pg.locator(f'[data-cluster="{ids["gb"]}"] .rstu').count() == 3, 'tapping a group in the rollup opens that group')
pg.click('button:has-text("Collapse all")'); check(pg.locator('.cl-body').count() == 0, 'Collapse all'); pg.click('button:has-text("Expand all")'); check(pg.locator('.cl-body').count() == 4, 'Expand all (key + 2 groups + ungrouped)')
pg.click('button:has-text("Collapse all")'); pg.evaluate('window.scrollTo(0,0)'); pg.wait_for_timeout(200); pg.screenshot(path=OUT + 'review-tab-desktop.png')
pg.emulate_media(media='print')
check(pg.locator('section.cluster').first.get_attribute('data-cluster') == 'key' and pg.locator('.toolbar').is_hidden() and pg.locator('.cl-summary').first.is_visible(), 'print: key first, summaries visible, toolbar hidden')
pg.pdf(path='/tmp/review-print.pdf') if False else None; pg.emulate_media(media='screen')
pg.wait_for_timeout(1500); check(not writes, f'review tab made no database writes {writes[:2]}')
b.close()

# ---------- phone ----------
b, pg = signin('head_hoo', w=390, h=844)
pg.goto(U + '#/review'); pg.wait_for_selector('[data-cluster="key"]'); pg.locator('.toolbar select').nth(0).select_option('makeup'); pg.wait_for_selector(f'[data-cluster="{ids["ga"]}"]')
ow = pg.evaluate('document.documentElement.scrollWidth <= window.innerWidth + 1'); check(ow, 'phone: no sideways scrolling')
pg.locator('[data-cluster="key"]').screenshot(path=OUT + 'review-key-cluster-phone.png')
pg.locator(f'[data-cluster="{ids["ga"]}"]').screenshot(path=OUT + 'review-group-cluster-collapsed-phone.png')
pg.locator(f'[data-cluster="{ids["ga"]}"] .cl-head').click(); pg.wait_for_selector(f'[data-cluster="{ids["ga"]}"] .rstu')
check(pg.evaluate('document.documentElement.scrollWidth <= window.innerWidth + 1'), 'phone: expanded group fits the width')
pg.locator(f'[data-cluster="{ids["ga"]}"]').screenshot(path=OUT + 'review-group-cluster-expanded-phone.png')
pg.locator('[data-cluster="key"] .cl-head').click(); pg.wait_for_selector('.rollup'); pg.locator('[data-cluster="key"]').screenshot(path=OUT + 'review-key-cluster-expanded-phone.png')
b.close()

# ---------- Inverness: tab renders, other school's temp groups invisible ----------
b, pg = signin('head_inv', 'Inverness'); pg.goto(url_for('Inverness') + '#/review'); pg.wait_for_selector('[data-cluster="key"]')
check('Zz' not in pg.inner_text('.review') and pg.evaluate('TA_STORE.state.students.length') == 80, 'Inverness review renders; no Hoover data; 80 students')
b.close()

# ---------- cleanup (owner) ----------
b, pg = signin('owner'); r = pg.evaluate(CLEAN); b.close()
check(r[0] == n0, f'cleanup: Hoover back to {r[0]} students, {r[1]} groups')
summary()
