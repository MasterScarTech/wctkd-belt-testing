#!/usr/bin/env python3
"""Screenshots of the two separate school apps, and of a head instructor being refused by the other school's app. Needs Hoover to hold the CSV (imported through the UI here)."""
import sys; sys.path.insert(0, __file__.rsplit('/', 1)[0])
from lib import *
OUT = '/path/to/project/screenshots/'
CSV = '/path/to/project/data/testing-2026-11-11.csv'
with sync_playwright() as p:
    b, ctx, pg = session(p, 1280, 900, who='owner', school='Inverness'); pg.goto(url_for('Inverness') + '#/slot/6pm'); pg.wait_for_selector('.row[data-id]'); pg.wait_for_timeout(500); pg.screenshot(path=OUT + 'school-inverness-overview.png'); b.close()
    b, ctx, pg = session(p, 1280, 900, who='owner', school='Hoover')
    if pg.evaluate('TA_STORE.state.students.length') == 0:
        pg.screenshot(path=OUT + 'school-hoover-empty.png')
        pg.click('a.tab:has-text("Import")'); pg.wait_for_selector('#csv-file', state='attached'); pg.set_input_files('#csv-file', CSV); pg.wait_for_selector('#do-import'); pg.click('#do-import'); pg.wait_for_selector('.result', timeout=40000)
    pg.goto(url_for('Hoover') + '#/slot/6pm'); pg.wait_for_selector('.row[data-id]'); pg.wait_for_timeout(500); pg.screenshot(path=OUT + 'school-hoover-overview.png'); b.close()
    b, ctx, pg = session(p, 1280, 900, who='head_hoo', school='Hoover'); pg.goto(url_for('Hoover') + '#/slot/5pm'); pg.wait_for_selector('.row[data-id]'); pg.wait_for_timeout(500); pg.screenshot(path=OUT + 'school-hoover-head-instructor.png'); b.close()
    b, ctx, pg = launch(p, 1280, 900); c = creds('head_hoo'); pg.goto(url_for('Inverness')); pg.wait_for_selector('#login-email'); token_ready(pg)
    pg.fill('#login-email', c['email']); pg.fill('#login-password', c['password']); pg.click('#login-submit'); pg.wait_for_selector('#mfa-code'); pg.fill('#mfa-code', fresh_code(c['totp_secret'])); pg.click('#mfa-submit')
    pg.wait_for_selector('.auth p.error'); pg.screenshot(path=OUT + 'school-head-refused-other-school.png'); b.close()
print('done')
