import sys; sys.path.insert(0, __file__.rsplit('/', 1)[0])
from lib import *
OUT = '/path/to/project/screenshots/'
with sync_playwright() as p:
    for tag, w, h in (('desktop', 1280, 900), ('phone', 390, 844)):
        b, ctx, pg = session(p, w, h); pg.on('dialog', lambda d: d.accept())
        pg.goto(URL + '#/slot/6pm'); pg.wait_for_selector('#add-student'); pg.click('#add-student'); pg.wait_for_selector('#sf-first')
        pg.fill('#sf-first', 'Sample'); pg.fill('#sf-last', 'Walkin'); pg.select_option('#sf-belt', 'Green'); pg.fill('#sf-age', '10'); pg.fill('#sf-size', '3'); pg.select_option('#sf-pay', 'Check or cash at the school')
        pg.wait_for_timeout(300); pg.screenshot(path=OUT + f'{tag}-add-student-form.png')
        pg.click('#sf-save'); pg.wait_for_selector('.manual-tag'); pg.wait_for_timeout(4200); pg.screenshot(path=OUT + f'{tag}-overview-manual-tag.png')
        pg.locator('.row:has(.manual-tag) .namebtn').click(); pg.wait_for_selector('.edit-student'); pg.click('.edit-student'); pg.wait_for_selector('#sf-delete'); pg.click('#sf-delete')
        pg.wait_for_function("() => !TA_STORE.state.students.some(s => s.manual)")
        ctx.storage_state(path=STATE); b.close()
