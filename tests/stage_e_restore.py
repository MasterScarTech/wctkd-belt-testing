#!/usr/bin/env python3
"""Stage E: (1) an OLD export must not overwrite newer data; (2) re-import the original CSV so the test student's belt/age go back."""
import sys, csv; sys.path.insert(0, __file__.rsplit('/', 1)[0])
from lib import *
SRC = '/path/to/project/data/testing-2026-11-11.csv'
with sync_playwright() as p:
    b, ctx, pg = session(p)
    belt0 = pg.evaluate("() => TA_STORE.state.students.find(s => s.first_name === 'Jack' && s.last_name === 'Fulgham').belt")
    rows = list(csv.reader(open(SRC, encoding='utf-8-sig'))); head = rows[0]
    ix = {h.lower().replace(':', '').strip(): i for i, h in enumerate(head)}; col = lambda pre: next(i for k, i in ix.items() if k.startswith(pre))
    for r in rows[1:]:
        if r[col('student first')].strip() == 'Jack' and r[col('student last')].strip() == 'Fulgham': r[col('current belt')] = 'Green  '; r[col('completed on')] = '10/01/2026 08:00 AM  '
    with open('/tmp/ta-stale.csv', 'w', newline='') as f: csv.writer(f).writerows(rows)
    pg.click('a.tab:has-text("Import")'); pg.wait_for_selector('#csv-file', state='attached'); pg.set_input_files('#csv-file', '/tmp/ta-stale.csv'); pg.wait_for_selector('#do-import'); pg.click('#do-import'); pg.wait_for_selector('.result', timeout=30000)
    s = [pg.locator('.stat').nth(i).inner_text().split()[0] for i in range(3)]
    belt1 = pg.evaluate("() => TA_STORE.state.students.find(s => s.first_name === 'Jack' && s.last_name === 'Fulgham').belt")
    check(belt1 == belt0 and s == ['0', '0', '80'], f'old export ignored: belt stays {belt1}; added/updated/unchanged = {s}')
    pg.set_input_files('#csv-file', SRC); pg.wait_for_selector('#do-import'); pg.click('#do-import'); pg.wait_for_selector('.result', timeout=30000)
    s = [pg.locator('.stat').nth(i).inner_text().split()[0] for i in range(3)]
    j = pg.evaluate("() => { const s = TA_STORE.state.students.find(s => s.first_name === 'Jack' && s.last_name === 'Fulgham'); return [s.belt, s.age]; }")
    check(j == ['Red', 6] and s == ['0', '1', '79'], f'original file restores the test student: {j}; added/updated/unchanged = {s}')
    b.close()
summary()
