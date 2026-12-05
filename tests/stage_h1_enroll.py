#!/usr/bin/env python3
"""Stage H1: give each temp head instructor / administrator a 2-step factor (the staff site requires it for their roles)."""
import sys; sys.path.insert(0, __file__.rsplit('/', 1)[0])
from lib import *
for who, school in (('head_inv', 'Inverness'), ('head_hoo', 'Hoover'), ('other', 'Inverness')):
    with sync_playwright() as p:
        b, ctx, pg = launch(p)
        login(pg, None, who, url_for(school))
        pg.wait_for_selector('.auth .error, .tabs', timeout=30000)
        check('does not have access' in pg.inner_text('.auth'), f'{who} without 2-step: no access yet (database rule)')
        r = pg.evaluate("""async () => { const e = await TA_STORE.sb.auth.mfa.enroll({ factorType: 'totp', friendlyName: 'beltapp-temp' }); return e.error ? { err: e.error.message } : { id: e.data.id, secret: e.data.totp.secret }; }""")
        check('secret' in r, f'{who}: factor enrolled')
        c = creds(who); c['totp_secret'] = r['secret']; save_creds(c, who)
        v = pg.evaluate("""async ([id, code]) => { const sb = TA_STORE.sb; const ch = await sb.auth.mfa.challenge({ factorId: id }); if (ch.error) return ch.error.message;
          const vr = await sb.auth.mfa.verify({ factorId: id, challengeId: ch.data.id, code }); return vr.error ? vr.error.message : 'ok'; }""", [r['id'], fresh_code(r['secret'])])
        check(v == 'ok', f'{who}: 2-step verified ({v})'); b.close()
summary()
