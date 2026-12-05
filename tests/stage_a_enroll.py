#!/usr/bin/env python3
"""Stage A: sign in as the temp owner, see 'no access' (no 2-step yet), enroll a TOTP factor, sign in again with a code."""
import sys; sys.path.insert(0, __file__.rsplit('/', 1)[0])
from lib import *
with sync_playwright() as p:
    b, ctx, pg = launch(p)
    errs = []; pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
    login(pg)
    pg.wait_for_selector('.auth .error, .tabs', timeout=30000)
    check(pg.locator('.tabs').count() == 0 and 'does not have access' in pg.inner_text('.auth'), 'owner without a 2-step code is refused (database says no access)')
    r = pg.evaluate("""async () => { const sb = TA_STORE.sb; const e = await sb.auth.mfa.enroll({ factorType: 'totp', friendlyName: 'beltapp-temp' }); if (e.error) return { err: e.error.message };
      return { id: e.data.id, secret: e.data.totp.secret }; }""")
    check('secret' in r, 'temp factor enrolled')
    c = creds(); c['totp_secret'] = r['secret']; save_creds(c)
    code = fresh_code(r['secret'])
    v = pg.evaluate("""async ([id, code]) => { const sb = TA_STORE.sb; const ch = await sb.auth.mfa.challenge({ factorId: id }); if (ch.error) return ch.error.message;
      const vr = await sb.auth.mfa.verify({ factorId: id, challengeId: ch.data.id, code }); return vr.error ? vr.error.message : 'ok'; }""", [r['id'], code])
    check(v == 'ok', f'2-step verified ({v})')
    pg.evaluate("TA_STORE.sb.auth.signOut()"); pg.wait_for_timeout(500)
    login(pg, c['totp_secret'])
    check(pg.locator('.tabs').count() == 1, 'sign-in with email + password + 2-step code reaches the app')
    check(pg.evaluate("TA_STORE.state.loaded"), 'data loaded')
    pg.screenshot(path='/tmp/stage_a.png'); b.close()
summary()
