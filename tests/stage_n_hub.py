"""Live checks for the World Class Dojang hub (headed Chrome: Turnstile blocks headless).
Uses temporary example.com logins only; they are deleted in finally.
"""
import os, sys, time
sys.path.insert(0, os.path.dirname(__file__))
import hub_users
from playwright.sync_api import sync_playwright

HUB = os.environ.get('HUB_URL', 'https://example.com/')
# Until GoDaddy DNS is updated, serve the custom hostname from dojang-example.pages.dev
# so the Turnstile widget (which allows example.com, not *.pages.dev) can run.
HUB_PAGES = 'https://dojang-example.pages.dev'
CHROME = '/usr/bin/google-chrome'
OUT = os.environ.get('HUB_SHOTS', '/tmp/hub-shots/')
os.makedirs(OUT, exist_ok=True)
res = []

def check(c, m):
    res.append(bool(c)); print(('  PASS ' if c else '  FAIL ') + m, flush=True); return c

TOK = "() => { const i = document.querySelector('#login-captcha input[name=\"cf-turnstile-response\"]'); return i && i.value ? 1 : 0; }"

def token_ready(pg):
    for _ in range(3):
        try:
            pg.wait_for_function(TOK, timeout=9000); return True
        except Exception:
            bb = pg.locator('#login-captcha').bounding_box()
            if bb: pg.mouse.click(bb['x'] + 28, bb['y'] + bb['height'] / 2)
    return False

def _hub_proxy(ctx):
    def handle(route):
        u = route.request.url
        for host in ('https://www.example.com', 'https://example.com'):
            if u.startswith(host):
                u = HUB_PAGES + u[len(host):]
                break
        try:
            r = route.fetch(url=u)
            route.fulfill(response=r)
        except Exception:
            try:
                route.abort()
            except Exception:
                pass
    ctx.route('https://example.com/**', handle)
    ctx.route('https://www.example.com/**', handle)

def launch(p, width=1280, height=900):
    b = p.chromium.launch(executable_path=CHROME, headless=False, args=['--disable-blink-features=AutomationControlled'])
    ctx = b.new_context(viewport={'width': width, 'height': height})
    _hub_proxy(ctx)
    return b, ctx, ctx.new_page()

def close_browser(b, ctx):
    try:
        ctx.unroute_all(behavior='ignoreErrors')
    except Exception:
        pass
    b.close()

def creds(who):
    import json
    return json.load(open(hub_users.CRED))[who]

def login(pg, who):
    c = creds(who)
    pg.goto(HUB)
    pg.wait_for_selector('#login-email', timeout=30000)
    check(token_ready(pg), f'Turnstile token for {who}')
    pg.fill('#login-email', c['email'])
    pg.fill('#login-password', c['password'])
    pg.click('#login-submit')

def visible_apps(pg):
    return pg.eval_on_selector_all('#hub-cards a[data-app]', 'els => els.map(e => e.getAttribute("data-app"))')

def hrefs(pg):
    return dict(pg.eval_on_selector_all('#hub-cards a[data-app]', 'els => els.map(e => [e.getAttribute("data-app"), e.href])'))

def main():
    os.environ.setdefault('DISPLAY', ':8')
    hub_users.create()
    try:
        with sync_playwright() as p:
            # ----- signed out -----
            b, ctx, pg = launch(p)
            pg.goto(HUB)
            pg.wait_for_selector('#login-email', timeout=30000)
            check(pg.locator('#login-email').count() == 1, 'signed-out shows the login form')
            check(pg.locator('#hub-picker, #hub-cards, a[data-app]').count() == 0, 'signed-out does not show the app list')
            check('World Class Dojang' in (pg.text_content('h1') or ''), 'signed-out title is World Class Dojang')
            pg.screenshot(path=OUT + 'hub-signed-out.png')
            close_browser(b, ctx)

            # ----- owner: all four + staff -----
            b, ctx, pg = launch(p)
            login(pg, 'hub_owner')
            pg.wait_for_selector('#hub-picker', timeout=30000)
            apps = visible_apps(pg)
            check(apps == ['Inverness', 'Hoover', 'Kumdo', 'BBL', 'staff'], 'owner sees all four testing apps plus the staff site')
            links = hrefs(pg)
            check(links.get('Inverness') == 'https://inverness-testing.example.com/', 'owner Inverness link')
            check(links.get('Hoover') == 'https://hoover-testing.example.com/', 'owner Hoover link')
            check(links.get('Kumdo') == 'https://kumdo-testing.example.com/', 'owner Kumdo link')
            check(links.get('BBL') == 'https://bbl-testing.example.com/', 'owner BBL link')
            check(links.get('staff') == 'https://staff.example.com/', 'owner staff link is staff.example.com')
            # follow Inverness (may show that app's login — session is not shared)
            pg.goto(links['Inverness'])
            pg.wait_for_selector('#login-email, .tabs, .auth', timeout=30000)
            check('inverness-testing.example.com' in pg.url, 'owner Inverness link reaches the Inverness app')
            pg.screenshot(path=OUT + 'hub-owner.png')
            # staff link target already asserted; do not sign in to the staff site (2-step)
            close_browser(b, ctx)

            # ----- Inverness head: no Hoover -----
            b, ctx, pg = launch(p)
            login(pg, 'hub_head_inv')
            pg.wait_for_selector('#hub-picker, #hub-denied', timeout=30000)
            check(pg.locator('#hub-denied').count() == 0, 'Inverness head is not refused')
            apps = visible_apps(pg) if pg.locator('#hub-picker').count() else []
            check(apps == ['Inverness', 'Kumdo', 'BBL', 'staff'], 'Inverness head sees Inverness, Kumdo, BBL, and staff')
            check('Hoover' not in apps, 'Inverness head does not see Hoover Testing')
            links = hrefs(pg) if apps else {}
            check(links.get('staff') == 'https://staff.example.com/', 'Inverness head staff link is staff.example.com')
            pg.screenshot(path=OUT + 'hub-head-inv.png')
            close_browser(b, ctx)

            # ----- Hoover head: no Inverness -----
            b, ctx, pg = launch(p)
            login(pg, 'hub_head_hoo')
            pg.wait_for_selector('#hub-picker, #hub-denied', timeout=30000)
            check(pg.locator('#hub-denied').count() == 0, 'Hoover head is not refused')
            apps = visible_apps(pg) if pg.locator('#hub-picker').count() else []
            check(apps == ['Hoover', 'Kumdo', 'BBL', 'staff'], 'Hoover head sees Hoover, Kumdo, BBL, and staff')
            check('Inverness' not in apps, 'Hoover head does not see Inverness Testing')
            links = hrefs(pg) if apps else {}
            check(links.get('staff') == 'https://staff.example.com/', 'Hoover head staff link is staff.example.com')
            pg.screenshot(path=OUT + 'hub-head-hoo.png')
            close_browser(b, ctx)

            # ----- administrator refused, no glimpse of app list -----
            b, ctx, pg = launch(p)
            login(pg, 'hub_admin')
            pg.wait_for_selector('#hub-denied, #login-error', timeout=30000)
            check(pg.locator('#hub-denied').count() == 1, 'administrator is refused')
            check(pg.locator('#hub-picker, #hub-cards, a[data-app]').count() == 0, 'administrator does not see the app list')
            check('does not have access' in (pg.text_content('#hub-denied') or ''), 'administrator sees a clear refusal')
            pg.screenshot(path=OUT + 'hub-admin-refused.png')
            close_browser(b, ctx)

            # ----- existing testing apps still serve a login / are unchanged at the edge -----
            b, ctx, pg = launch(p)
            for label, url in (
                ('Inverness', 'https://inverness-testing.example.com/'),
                ('Hoover', 'https://hoover-testing.example.com/'),
                ('Kumdo', 'https://kumdo-testing.example.com/'),
                ('BBL', 'https://bbl-testing.example.com/'),
            ):
                pg.goto(url)
                pg.wait_for_selector('#login-email, .tabs', timeout=30000)
                check(pg.locator('#login-email, .tabs').count() >= 1, f'{label} testing app still loads')
            close_browser(b, ctx)
    finally:
        try:
            hub_users.delete()
        except Exception as e:
            print('CLEANUP ERROR (temp users may remain):', type(e).__name__, file=sys.stderr)
            raise

    print(f'\n{sum(res)}/{len(res)} checks passed')
    raise SystemExit(0 if all(res) else 1)

if __name__ == '__main__':
    main()
