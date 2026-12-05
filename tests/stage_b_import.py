#!/usr/bin/env python3
"""Stage B: initial import through the real UI, then a second import of the same file (must add nothing)."""
import sys, re; sys.path.insert(0, __file__.rsplit('/', 1)[0])
from lib import *
CSV = '/path/to/project/data/testing-2026-11-11.csv'
with sync_playwright() as p:
    b, ctx, pg = session(p, relogin=True)
    errs = []; pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
    n0 = pg.evaluate('TA_STORE.state.students.length'); check(n0 == 0, f'starts empty ({n0})')
    pg.click('a.tab:has-text("Import")'); pg.wait_for_selector('#csv-file', state='attached')
    pg.set_input_files('#csv-file', CSV); pg.wait_for_selector('#do-import')
    t = pg.inner_text('.preview'); print('   preview:', t.replace('\n', ' | ')[:300])
    check('81 rows' in t and '80 unique' in t, 'preview says 81 rows, 80 unique')
    pg.click('#do-import'); pg.wait_for_selector('.result', timeout=30000)
    stats = pg.inner_text('.stats').split(); print('   result:', pg.inner_text('.result').replace('\n', ' | ')[:300])
    check(pg.evaluate('TA_STORE.state.students.length') == 80, '80 students in the database after import')
    check(pg.locator('.stat').nth(0).inner_text().split()[0] == '80' and pg.locator('.stat').nth(1).inner_text().split()[0] == '0', 'summary: added 80, updated 0')
    check('1 repeated sign-up' in pg.inner_text('.result'), 'summary mentions the 1 merged duplicate')
    # same file again
    pg.set_input_files('#csv-file', CSV); pg.wait_for_selector('#do-import'); pg.click('#do-import'); pg.wait_for_selector('.result', timeout=30000)
    s = [pg.locator('.stat').nth(i).inner_text().split()[0] for i in range(3)]
    check(s == ['0', '0', '80'], f're-import of the same file: added/updated/unchanged = {s}')
    check(pg.evaluate('TA_STORE.state.students.length') == 80, 'still 80 students after re-import (no duplicates)')
    check('Last imported' in pg.inner_text('.topbar') and ' CT' in pg.inner_text('.topbar'), 'top bar shows "Last imported … CT": ' + pg.inner_text('.brand small'))
    check(not errs, f'no console errors {errs[:3]}')
    b.close()
summary()
