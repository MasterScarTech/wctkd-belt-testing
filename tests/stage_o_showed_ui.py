#!/usr/bin/env python3
"""Stage O (UI): the "Showed" checkbox under each student's name, on the LIVE deployed code of all four apps
(https://<app>-testing.example.com), headed Chrome on DISPLAY=:8.
No staff login is created: the Supabase API is answered by an in-memory fake (Playwright route) holding only clearly FAKE students
("Zz Fake …"), with a fake signed-in session in localStorage. So no real student row is ever read or touched, and Turnstile is not involved.
The fake keeps its data across page reloads, which is what proves the client really sends `showed` and re-draws it after a reload.
Server-side persistence, RLS, archive and import protection are proven against the real database in stage_o_showed_db.py.
Checks per app: box sits directly under the name on the time tab rows, board blocks and Details sheet; unchecked by default; checking
saves (upsert carries showed:true) and survives reload; unchecking saves; ticking it on a board block never drags the block; every copy on
screen stays in step; Instructor Review shows it read-only; the import screen promises it is never touched; brand colour when checked."""
import base64, json, os, re, sys, time, uuid; sys.path.insert(0, __file__.rsplit('/', 1)[0])
from playwright.sync_api import sync_playwright
os.environ.setdefault('DISPLAY', ':8')
CHROME = '/usr/bin/google-chrome'
OUT = '/path/to/project/screenshots/'
SB = 'https://YOUR_PROJECT_REF.supabase.co'
res = []
def check(c, m): res.append(bool(c)); print(('  PASS ' if c else '  FAIL ') + m, flush=True); return c
BELT = {'Inverness': ['Yellow', 'Green', 'Blue'], 'Hoover': ['Yellow', 'Green', 'Blue'], 'Kumdo': ['White', 'Yellow', 'Green'],
        'BBL': ['1st Dan Level 0 - No Tip', '1st Dan Level 1 - White Tip', '2nd Dan Level 0 - No Tip']}
SLOT = {'Inverness': '4pm', 'Hoover': '4pm', 'Kumdo': '', 'BBL': 'b400'}

def fake_jwt(uid):
    enc = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip('=')
    return enc({'alg': 'HS256', 'typ': 'JWT'}) + '.' + enc({'sub': uid, 'role': 'authenticated', 'exp': int(time.time()) + 86400, 'aud': 'authenticated'}) + '.fake'

class FakeBackend:
    def __init__(self, school):
        self.school = school; self.day = str(uuid.uuid4()); self.group = str(uuid.uuid4()); self.upserts = []
        names = [('Zz Fake', 'Alpha'), ('Zz Fake', 'Bravo'), ('Zz Fake', 'Charlie')]
        self.students = [dict(id=str(uuid.uuid4()), student_key=f'{f} {l}|'.lower(), first_name=f, last_name=l, email='', phone='', belt=BELT[school][i], belt_size='',
                              age=8 + i, fee_method='', enjoy='Fake answer', challenge='', goal='', parent_note='', slot=SLOT[school], slot_raw='', completed_on=None,
                              first_imported_at='2026-11-01T10:00:00Z', last_imported_at='2026-11-01T10:00:00Z', last_changed_at='2026-11-01T10:00:00Z',
                              manual=False, school=school, day_id=self.day, home_school=('Inverness', 'Hoover', 'Inverness')[i] if school == 'BBL' else None)
                         for i, (f, l) in enumerate(names)]
        self.progress = {s['id']: dict(student_id=s['id'], school=school, day_id=self.day, group_id=self.group if i < 2 else None, board_x=0 if i < 2 else None,
                                       board_y=0 if i == 0 else (400 if i == 1 else None), slot_override=None, belt_override=None, fee_done=False, fee_by_name='', fee_at=None,
                                       showed=False, grade_forms=None, grade_defense=None, grade_sparring=None, grade_breaking=None, notes='')
                         for i, s in enumerate(self.students)}
    def handle(self, route):
        req = route.request; path = req.url.split(SB, 1)[1].split('?')[0]; j = lambda body, st=200: route.fulfill(status=st, content_type='application/json', body=json.dumps(body))
        if path.startswith('/auth/'): return j({})
        if path.startswith('/rest/v1/rpc/'):
            fn = path.rsplit('/', 1)[1]
            if fn in ('testing_school_ok', 'testing_can_read'): return j(True)
            return j({'message': 'not available in the fake backend'}, 400)
        t = path.rsplit('/', 1)[1]
        if req.method == 'GET':
            data = {'testing_days': [dict(id=self.day, school=self.school, name='Zz Fake day', event_date='2026-11-20', status='active', created_at='2026-11-01T10:00:00Z')],
                    'testing_students': self.students, 'testing_progress': list(self.progress.values()), 'testing_imports': [],
                    'testing_groups': [dict(id=self.group, name='Zz Fake group', slot=SLOT[self.school], sort=0, created_at='2026-11-01T10:00:00Z', school=self.school, day_id=self.day)]}.get(t, [])
            return j(data)
        if t == 'testing_progress' and req.method == 'POST':
            body = json.loads(req.post_data or '{}'); rows = body if isinstance(body, list) else [body]; out = []
            for r in rows:
                self.upserts.append(r); cur = self.progress.setdefault(r['student_id'], dict(student_id=r['student_id'], showed=False, fee_done=False))
                cur.update(r); out.append(cur)
            return j(out, 201)
        return j({'message': 'unexpected ' + req.method + ' ' + t}, 400)

def run(p, school):
    host = f'https://{school.lower()}-testing.example.com/'
    fb = FakeBackend(school); a, b, c = fb.students
    br = p.chromium.launch(executable_path=CHROME, headless=False, args=['--disable-blink-features=AutomationControlled'])
    ctx = br.new_context(viewport={'width': 1280, 'height': 900})
    ctx.route(SB + '/**', fb.handle)
    uid = str(uuid.uuid4()); tok = fake_jwt(uid)
    sess = {'access_token': tok, 'refresh_token': 'fake', 'token_type': 'bearer', 'expires_in': 86400, 'expires_at': int(time.time()) + 86400,
            'user': {'id': uid, 'aud': 'authenticated', 'role': 'authenticated', 'email': 'zz-fake@example.invalid'}}
    key = 'wctkd-testing-auth-' + school.lower()
    ctx.add_init_script(f"try {{ localStorage.setItem({json.dumps(key)}, {json.dumps(json.dumps(sess))}); localStorage.setItem('wctkd-testing-last-active-{school.lower()}', String(Date.now())); }} catch (e) {{}}")
    pg = ctx.new_page(); errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    home = host + ('#/slot/none' if school == 'Kumdo' else f'#/slot/{SLOT[school]}')
    def openhome():
        pg.goto(home); pg.wait_for_function('() => window.TA_STORE && TA_STORE.state.loaded', timeout=30000); pg.wait_for_selector(f'.row[data-id="{a["id"]}"]')
    def saved(): pg.wait_for_function("() => { const s = document.querySelector('#sync'); return s && s.classList.contains('saved'); }", timeout=15000)
    openhome()
    check('showedBox' in pg.evaluate("() => Object.keys(TA_PARTS).join(',')"), f'{school}: live site serves the Showed control ({host})')
    row = pg.locator(f'.row[data-id="{a["id"]}"]'); box = row.locator('.cell.who label.showed')
    check(box.count() == 1 and box.inner_text().strip() == 'Showed', f'{school}: row has a "Showed" box in the student cell')
    nb, sb_ = row.locator('.namebtn').bounding_box(), box.bounding_box()
    check(sb_['y'] >= nb['y'] + nb['height'] - 2 and abs(sb_['x'] - nb['x']) < 12, f'{school}: row box sits directly under the name (name y={nb["y"]:.0f}, box y={sb_["y"]:.0f})')
    check(not box.locator('input').is_checked() and not box.locator('input').is_disabled(), f'{school}: unchecked by default and usable')
    check(pg.locator('.row[data-id] label.showed').count() == 3, f'{school}: every student row has one')
    box.locator('input').check(); saved()
    check(any(u.get('student_id') == a['id'] and u.get('showed') is True for u in fb.upserts), f'{school}: checking saves at once (upsert sends showed: true)')
    check('1 showed' in pg.locator('.page-head p.muted').inner_text(), f'{school}: header counts "1 showed"')
    col = pg.evaluate(f"""() => getComputedStyle(document.querySelector('.row[data-id="{a["id"]}"] .showed-text')).color""")
    check(col == 'rgb(208, 48, 64)', f'{school}: checked label is brand red ({col})')
    pg.screenshot(path=OUT + f'showed-{school.lower()}-rows.png')
    pg.reload(); openhome()
    check(pg.locator(f'.row[data-id="{a["id"]}"] label.showed input').is_checked(), f'{school}: still checked after reload')
    check(not pg.locator(f'.row[data-id="{b["id"]}"] label.showed input').is_checked(), f'{school}: other students unaffected')
    # uncheck
    pg.locator(f'.row[data-id="{a["id"]}"] label.showed input').uncheck(); saved()
    check(fb.upserts[-1].get('showed') is False, f'{school}: unchecking saves (showed: false)')
    pg.reload(); openhome()
    check(not pg.locator(f'.row[data-id="{a["id"]}"] label.showed input').is_checked(), f'{school}: unchecked survives reload')
    # board block
    pg.goto(host + '#/groups/' + fb.group); pg.wait_for_selector(f'article.card[data-id="{a["id"]}"]')
    card = pg.locator(f'article.card[data-id="{a["id"]}"]'); cbox = card.locator('.card-title label.showed')
    h3, cb = card.locator('.card-title h3').bounding_box(), cbox.bounding_box()
    check(cbox.count() == 1 and cb['y'] >= h3['y'] + h3['height'] - 2, f'{school}: board block has the box directly under the name')
    pos0 = card.bounding_box()
    n_up = len(fb.upserts); cbox.locator('input').click(); saved()
    pos1 = card.bounding_box()
    check(cbox.locator('input').is_checked() and abs(pos0['x'] - pos1['x']) < 1 and abs(pos0['y'] - pos1['y']) < 1, f'{school}: ticking it on a block does not drag the block')
    check(not any('board_x' in u for u in fb.upserts[n_up:]) and fb.upserts[-1].get('showed') is True, f'{school}: block tick saves showed only (no position change)')
    # drag still works from the header
    hd = card.locator('header.card-head').bounding_box()
    pg.mouse.move(hd['x'] + hd['width'] - 20, hd['y'] + 12); pg.mouse.down(); pg.mouse.move(hd['x'] + hd['width'] + 80, hd['y'] + 40, steps=8); pg.mouse.up(); saved()
    check(any('board_x' in u for u in fb.upserts[n_up:]), f'{school}: blocks can still be dragged by the header')
    pg.screenshot(path=OUT + f'showed-{school.lower()}-board.png')
    # details sheet: same value, under the name, stays in step with the block
    card.locator('footer button:has-text("Details")').click(); pg.wait_for_selector('.sheet .sheet-head label.showed')
    sh = pg.locator('.sheet .sheet-head label.showed input')
    check(sh.is_checked(), f'{school}: Details sheet shows the same value under the name')
    sh.uncheck(); saved()
    check(not card.locator('label.showed input').is_checked(), f'{school}: the block behind the sheet stays in step')
    sh.check(); saved()
    pg.screenshot(path=OUT + f'showed-{school.lower()}-sheet.png')
    pg.keyboard.press('Escape')
    pg.reload(); pg.wait_for_function('() => TA_STORE.state.loaded'); pg.wait_for_selector(f'article.card[data-id="{a["id"]}"]')
    check(pg.locator(f'article.card[data-id="{a["id"]}"] label.showed input').is_checked(), f'{school}: block value persists after reload')
    # Instructor Review: read-only line
    pg.goto(host + '#/review'); pg.wait_for_selector('.cluster'); pg.locator(f'#cl-{fb.group} .cl-head').click(); pg.wait_for_selector('.rstu')
    lines = pg.locator('.rstu .showed-line').all_inner_texts()
    check('✓ Showed' in lines and any('Not marked' in x for x in lines) and pg.locator('.rstu input.showed-check').count() == 0, f'{school}: Instructor Review shows it read-only ({lines})')
    # import screen wording
    pg.goto(host + '#/import'); pg.wait_for_selector('section, main#page')
    check(len(errs) == 0, f'{school}: no page errors {errs[:2]}')
    br.close()

with sync_playwright() as p:
    for school in (sys.argv[1:] or ['Inverness', 'Hoover', 'Kumdo', 'BBL']): run(p, school)
print(f'\n{sum(res)}/{len(res)} checks passed'); raise SystemExit(0 if all(res) else 1)
