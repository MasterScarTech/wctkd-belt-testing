import sys, json; sys.path.insert(0, __file__.rsplit('/', 1)[0])
from lib import *
OUT = '/path/to/project/screenshots/'; U = url_for('Hoover'); PW = sync_playwright().start(); gid = json.load(open('/tmp/stage_j_ids.json'))['gid']
def signin(w, h):
    b, ctx, pg = launch(PW, w, h); pg.on('dialog', lambda d: d.accept()); c = creds('head_hoo'); pg.goto(U); pg.wait_for_selector('#login-email'); token_ready(pg)
    pg.fill('#login-email', c['email']); pg.fill('#login-password', c['password']); pg.click('#login-submit'); pg.wait_for_selector('.tabs', timeout=30000); pg.wait_for_function('() => TA_STORE.state.loaded'); return b, pg
b, pg = signin(1280, 860)
pg.goto(U + '#/groups/' + gid); pg.wait_for_selector('.card')
pg.select_option('#board-gap', 'normal'); pg.wait_for_timeout(800)
for size, nm in (('s', 'small'), ('m', 'medium'), ('l', 'large')):
    pg.goto(U + '#/groups/' + gid); pg.wait_for_selector('.card'); pg.select_option('#board-size', size); pg.wait_for_timeout(400)
    pg.click('button:has-text("Tidy up")'); pg.wait_for_timeout(1200); pg.evaluate('window.scrollTo(0,0)'); pg.wait_for_timeout(300)
    pg.screenshot(path=OUT + f'board-{nm}-desktop.png')
b.close()
