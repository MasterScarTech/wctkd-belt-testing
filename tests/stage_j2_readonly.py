import sys, json; sys.path.insert(0, __file__.rsplit('/', 1)[0])
from lib import *
PW = sync_playwright().start(); ids = json.load(open('/tmp/stage_j_ids.json'))['ids']
def signin(who, school):
    b, ctx, pg = launch(PW, 1280, 900); errs = []; pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' and 'transparent' not in m.text and 'cloudflare' not in m.text and 'data:,' not in m.text else None)
    c = creds(who); pg.goto(url_for(school)); pg.wait_for_selector('#login-email'); token_ready(pg)
    pg.fill('#login-email', c['email']); pg.fill('#login-password', c['password']); pg.click('#login-submit'); pg.wait_for_selector('.tabs, .auth p.error', timeout=30000)
    if pg.locator('.tabs').count(): pg.wait_for_function('() => TA_STORE.state.loaded')
    return b, pg, errs
# Inverness head: controls present, nothing clicked
b, pg, errs = signin('head_inv', 'Inverness'); U = url_for('Inverness')
n = pg.evaluate('TA_STORE.state.students.length'); check(n == 80, f'Inverness still has 80 students ({n})')
pg.goto(U + '#/slot/6pm'); pg.wait_for_selector('.row[data-id]')
rows = pg.locator('.row[data-id]').count(); fees = pg.locator('.row[data-id] .cell.pay input.fee-check:not([disabled])').count()
check(rows > 0 and fees == rows, f'Inverness 6 PM: every row has an enabled fee checkbox ({fees}/{rows})')
pg.locator('.row[data-id] .namebtn').first.click(); check(pg.locator('.row[data-id] .belt-select').count() == 1, 'Inverness: belt dropdown in row details (not changed)')
pg.screenshot(path='/path/to/project/screenshots/fee-checkbox-inverness-desktop.png')
check(not errs, f'Inverness: no console errors {errs[:2]}'); b.close()
# admin with no school: read-only on Hoover
b, pg, errs = signin('other', 'Hoover'); U = url_for('Hoover')
if pg.locator('.tabs').count():
    pg.goto(U + '#/slot/makeup'); pg.wait_for_selector(f'.row[data-id="{ids[0]}"]')
    r = pg.locator(f'.row[data-id="{ids[0]}"]')
    check(r.locator('input.fee-check').is_disabled(), 'viewer: fee checkbox is shown but disabled')
    r.locator('.namebtn').click(); check(pg.locator('.belt-select').count() == 0, 'viewer: no belt dropdown')
else: check(True, 'viewer: no access to Hoover at all (sign-in refused)')
b.close(); summary()
