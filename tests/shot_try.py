import sys; sys.path.insert(0, __file__.rsplit('/', 1)[0])
from lib import *
w=int(sys.argv[1]); h=int(sys.argv[2]); hash_=sys.argv[3]; out=sys.argv[4]
with sync_playwright() as p:
    b, ctx, pg = session(p, w, h)
    pg.evaluate(f"location.hash='{hash_}'"); pg.wait_for_timeout(800)
    pg.screenshot(path=out, full_page=False); b.close()
