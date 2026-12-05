#!/usr/bin/env python3
"""Final state: one real import of the CSV into the Inverness app (Hoover stays empty)."""
import sys; sys.path.insert(0, __file__.rsplit('/', 1)[0])
from lib import *
with sync_playwright() as p:
    b, ctx, pg = session(p, who='owner', school='Inverness')
    check(pg.evaluate('TA_STORE.state.students.length') == 0, 'Inverness starts empty')
    pg.click('a.tab:has-text("Import")'); pg.wait_for_selector('#csv-file', state='attached'); pg.set_input_files('#csv-file', '/path/to/project/data/testing-2026-11-11.csv'); pg.wait_for_selector('#do-import'); pg.click('#do-import'); pg.wait_for_selector('.result', timeout=40000)
    s = [pg.locator('.stat').nth(i).inner_text().split()[0] for i in range(3)]; check(s == ['80', '0', '0'], f'added/updated/unchanged {s}')
    check(pg.evaluate('TA_STORE.state.students.length') == 80, '80 Inverness students'); b.close()
summary()
