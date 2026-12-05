#!/usr/bin/env python3
"""Screenshots: time control + testing-day controls. Inverness = live data (read only, nothing is changed); Hoover = test days."""
import sys; sys.path.insert(0, __file__.rsplit('/', 1)[0])
from lib import *
OUT = '/path/to/project/screenshots/'
PW = sync_playwright().start()
def signin(school, w, h):
    b, ctx, pg = launch(PW, w, h); c = creds('owner'); pg.goto(url_for(school)); pg.wait_for_selector('#login-email'); token_ready(pg)
    pg.fill('#login-email', c['email']); pg.fill('#login-password', c['password']); pg.click('#login-submit'); pg.wait_for_selector('.tabs', timeout=30000); pg.wait_for_function('() => TA_STORE.state.loaded'); return b, ctx, pg
U = url_for('Inverness')
b, ctx, pg = signin('Inverness', 1280, 900); pg.goto(U + '#/slot/6pm'); pg.wait_for_selector('.row[data-id]'); pg.wait_for_timeout(600); pg.screenshot(path=OUT + 'time-control-inverness-desktop.png')
pg.locator('.row[data-id] input[type=checkbox]').nth(1).check(); pg.locator('.row[data-id] input[type=checkbox]').nth(2).check(); pg.wait_for_selector('#change-time'); pg.wait_for_timeout(300); pg.screenshot(path=OUT + 'time-bulk-inverness-desktop.png')
pg.goto(U + '#/days'); pg.wait_for_selector('#archive-day'); pg.click('#new-day'); pg.wait_for_selector('#nd-name', state='visible'); pg.wait_for_timeout(300); pg.screenshot(path=OUT + 'testing-day-controls-inverness-desktop.png'); b.close()
b, ctx, pg = signin('Inverness', 390, 844); pg.goto(U + '#/slot/6pm'); pg.wait_for_selector('.row[data-id]'); pg.wait_for_timeout(600); pg.screenshot(path=OUT + 'time-control-inverness-phone.png')
pg.goto(U + '#/days'); pg.wait_for_selector('#archive-day'); pg.wait_for_timeout(300); pg.screenshot(path=OUT + 'testing-day-controls-inverness-phone.png'); b.close()
H = url_for('Hoover'); b, ctx, pg = signin('Hoover', 1280, 900)
pg.goto(H + '#/days'); pg.wait_for_selector('.view-archived'); pg.wait_for_timeout(300); pg.screenshot(path=OUT + 'testing-days-archived-list-hoover-desktop.png')
pg.locator('.day-card.arch:has-text("Nov 2026") .view-archived').click(); pg.wait_for_selector('.row[data-id]'); pg.wait_for_timeout(600); pg.screenshot(path=OUT + 'testing-day-viewing-archived-hoover-desktop.png'); b.close()
print('done')
