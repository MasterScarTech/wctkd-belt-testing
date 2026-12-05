#!/usr/bin/env python3
"""Final clean import of the first CSV through the real UI (after test data was removed)."""
import sys; sys.path.insert(0, __file__.rsplit('/', 1)[0])
from lib import *
CSV = '/path/to/project/data/testing-2026-11-11.csv'
with sync_playwright() as p:
    b, ctx, pg = session(p)
    check(pg.evaluate("() => TA_STORE.state.students.length") == 0, 'database empty before the final import')
    pg.click('a.tab:has-text("Import")'); pg.wait_for_selector('#csv-file', state='attached'); pg.set_input_files('#csv-file', CSV); pg.wait_for_selector('#do-import'); pg.click('#do-import'); pg.wait_for_selector('.result', timeout=30000)
    s = [pg.locator('.stat').nth(i).inner_text().split()[0] for i in range(3)]
    check(s == ['80', '0', '0'], f'final import: added/updated/unchanged = {s}')
    counts = pg.evaluate("() => B = ['4pm','5pm','6pm','7pm','makeup'].map(k => TA_STORE.state.students.filter(s => s.slot === k).length)")
    check(counts == [17, 22, 27, 13 - 1, 2], f'students per time {counts}')
    pg.screenshot(path='/path/to/project/screenshots/desktop-import.png'); b.close()
summary()
