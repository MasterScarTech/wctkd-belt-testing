#!/usr/bin/env python3
"""Builds a small demo group (6 PM Group A) through the UI and saves desktop + phone screenshots to /path/to/project/screenshots/."""
import sys; sys.path.insert(0, __file__.rsplit('/', 1)[0])
from lib import *
OUT = '/path/to/project/screenshots/'
def waitsaved(pg): pg.wait_for_function("() => { const s = document.querySelector('#sync'); return s && s.classList.contains('saved'); }", timeout=30000)
with sync_playwright() as p:
    b, ctx, pg = session(p, 1280, 900)
    pg.evaluate("async () => { const sb = TA_STORE.sb; await sb.from('testing_progress').delete().not('student_id', 'is', null); await sb.from('testing_groups').delete().not('id', 'is', null); await TA_STORE.load(); }")
    pg.goto(URL + '#/slot/6pm'); pg.wait_for_selector('.row[data-id]')
    for i in (0, 2, 4, 9, 14, 20): pg.locator('.row[data-id] input[type=checkbox]').nth(i).check()
    pg.select_option('#group-pick', '__new'); pg.fill('#new-group-name', '6 PM Group A'); pg.click('#add-to-group'); pg.wait_for_selector('.group-tag'); waitsaved(pg)
    # overview with a selection showing the action bar
    for i in (1, 3): pg.locator('.row[data-id] input[type=checkbox]').nth(i).check()
    pg.wait_for_timeout(4500); pg.screenshot(path=OUT + 'desktop-overview-6pm.png')
    for i in (1, 3): pg.locator('.row[data-id] input[type=checkbox]').nth(i).uncheck()
    pg.goto(URL + '#/groups'); pg.wait_for_selector('.card'); waitsaved(pg)
    plan = {0: 'ABAA', 1: 'BCBA', 2: 'AB', 3: 'C', 5: 'AAAA'}
    for ci, letters in plan.items():
        for ri, L in enumerate(letters):
            pg.locator('.card').nth(ci).locator('.grade-row').nth(ri).locator('.g' + L).click()
    waitsaved(pg)
    pg.locator('.card').nth(1).locator('button:has-text("Details")').click(); pg.wait_for_selector('.sheet')
    pg.fill('#note-box', 'Great focus on forms. Board break took two tries; let him try a harder board next time. Keep guard up in sparring.')
    pg.wait_for_selector('.note-status:has-text("Saved")'); waitsaved(pg)
    pg.wait_for_timeout(300); pg.screenshot(path=OUT + 'desktop-details-sheet.png'); pg.keyboard.press('Escape'); waitsaved(pg)
    pg.wait_for_timeout(300); pg.screenshot(path=OUT + 'desktop-board.png')
    pg.click('a.tab:has-text("Instructor Review")'); pg.wait_for_selector('.rcard'); pg.screenshot(path=OUT + 'desktop-instructor-review.png')
    pg.click('a.tab:has-text("Import")'); pg.wait_for_selector('.history'); pg.screenshot(path=OUT + 'desktop-import.png')
    ctx.storage_state(path=STATE); b.close()
    # phone
    b, ctx, pg = session(p, 390, 844)
    pg.goto(URL + '#/slot/6pm'); pg.wait_for_selector('.row[data-id]'); pg.screenshot(path=OUT + 'phone-overview-6pm.png')
    pg.goto(URL + '#/groups'); pg.wait_for_selector('.card'); pg.wait_for_timeout(300); pg.screenshot(path=OUT + 'phone-board.png')
    pg.screenshot(path=OUT + 'phone-board-full.png', full_page=True)
    b.close()
    # iPad portrait
    b, ctx, pg = session(p, 820, 1180)
    pg.goto(URL + '#/groups'); pg.wait_for_selector('.card'); pg.wait_for_timeout(300); pg.screenshot(path=OUT + 'ipad-board.png'); b.close()
print('done')
