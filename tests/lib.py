"""Shared helpers for the live checks of the Belt Testing app (headed Chrome on the box: Turnstile challenges headless browsers).
Uses the temporary owner login in /path/to/secrets/testing-temp-owner.json (never printed)."""
import base64, hashlib, hmac, json, os, struct, time
from playwright.sync_api import sync_playwright
KUMDO_HOST = 'kumdo-testing.example.com'
BBL_HOST = 'bbl-testing.example.com'
def url_for(school):
    if school == 'Kumdo': return f'https://{KUMDO_HOST}/'
    if school == 'BBL': return f'https://{BBL_HOST}/'
    return f'https://{school.lower()}-testing.staff-example.pages.dev/'
def _kumdo_proxy(ctx):
    # Until the GoDaddy CNAMEs exist, serve https://kumdo-testing / bbl-testing.example.com from the deployed <name>.pages.dev
    # (same files and headers). The browser keeps the custom hostname, which the Turnstile widget already allows.
    def make(host):
        def handle(route):
            u = route.request.url.replace(host, host.split('.')[0] + '.pages.dev', 1)
            r = route.fetch(url=u); route.fulfill(response=r)
        return handle
    for host in (KUMDO_HOST, BBL_HOST): ctx.route(f'https://{host}/**', make(host))
URL = os.environ.get('TA_URL', url_for('Inverness'))
CHROME = '/usr/bin/google-chrome'
CRED = '/path/to/secrets/testing-temp-users.json'   # {who: {email, password, totp_secret, role, school}}
res = []
def check(c, m): res.append(bool(c)); print(('  PASS ' if c else '  FAIL ') + m, flush=True); return c
def creds(who='owner'): return json.load(open(CRED))[who]
def save_creds(d, who='owner'):
    a = json.load(open(CRED)); a[who] = d
    fd = os.open(CRED, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600); os.write(fd, json.dumps(a).encode()); os.close(fd)
def totp(secret, t=None):
    key = base64.b32decode(secret.replace(' ', '').upper() + '=' * (-len(secret.replace(' ', '')) % 8))
    h = hmac.new(key, struct.pack('>Q', int((t or time.time()) // 30)), hashlib.sha1).digest()
    o = h[-1] & 15; return '%06d' % ((struct.unpack('>I', h[o:o + 4])[0] & 0x7fffffff) % 1000000)
def fresh_code(secret):
    while True:
        if 30 - time.time() % 30 > 4: return totp(secret)
        time.sleep(1)
TOK = "() => { const i = document.querySelector('#login-captcha input[name=\"cf-turnstile-response\"]'); return i && i.value ? 1 : 0; }"
def token_ready(pg):
    for _ in range(3):
        try: pg.wait_for_function(TOK, timeout=9000); return True
        except Exception:
            bb = pg.locator('#login-captcha').bounding_box()
            if bb: pg.mouse.click(bb['x'] + 28, bb['y'] + bb['height'] / 2)
    return False
def launch(p, width=1280, height=900, **kw):
    b = p.chromium.launch(executable_path=CHROME, headless=False, args=['--disable-blink-features=AutomationControlled'])
    ctx = b.new_context(viewport={'width': width, 'height': height}, **kw)
    _kumdo_proxy(ctx)
    return b, ctx, ctx.new_page()
def login(pg, totp_secret=None, who='owner', url=None):
    c = creds(who)
    pg.goto(url or URL); pg.wait_for_selector('#login-email')
    check(token_ready(pg), 'Turnstile widget issues a token')
    pg.fill('#login-email', c['email']); pg.fill('#login-password', c['password']); pg.click('#login-submit')
    if totp_secret:
        pg.wait_for_selector('#mfa-code', timeout=30000)
        pg.fill('#mfa-code', fresh_code(totp_secret)); pg.click('#mfa-submit')
        pg.wait_for_selector('.tabs', timeout=30000)
def summary():
    print(f'\n{sum(res)}/{len(res)} checks passed'); raise SystemExit(0 if all(res) else 1)

def session(p, width=1280, height=900, relogin=False, who='owner', school='Inverness'):
    """Browser page already signed in to one school's app (reuses a saved session; signs in with the 2-step code when needed)."""
    c = creds(who); url = url_for(school); state = f'/tmp/ta-state-{who}-{school}.json'
    if not relogin and os.path.exists(state):
        b = p.chromium.launch(executable_path=CHROME, headless=False, args=['--disable-blink-features=AutomationControlled'])
        ctx = b.new_context(viewport={'width': width, 'height': height}, storage_state=state); pg = ctx.new_page()
        pg.goto(url); pg.wait_for_selector('.tabs, #login-email', timeout=30000)
        if pg.locator('.tabs').count(): pg.wait_for_function('() => TA_STORE.state.loaded', timeout=30000); return b, ctx, pg
        b.close()
    b, ctx, pg = launch(p, width, height); login(pg, c.get('totp_secret'), who, url)
    pg.wait_for_function('() => TA_STORE.state.loaded', timeout=30000)
    ctx.storage_state(path=state); os.chmod(state, 0o600); return b, ctx, pg
STATE = '/tmp/ta-state-owner-Inverness.json'
