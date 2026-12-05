# World Class Belt Testing app

Private web app for the owner to run belt testing: students by testing time, named testing groups,
a draggable board, one-tap A/B/C grades, notes, a read-only instructor view and a CSV import that never duplicates.

**Two completely separate apps** (no switcher, no combined view; each only ever reads/writes its own school):
- Inverness: https://inverness-testing.example.com (legacy: https://inverness-testing.staff-example.pages.dev)
- Hoover:    https://hoover-testing.example.com (legacy: https://hoover-testing.staff-example.pages.dev)
- (old https://belt-testing.staff-example.pages.dev redirects to Inverness)

Sign in with the World Class Staff login (email + password + Turnstile). **No 2-step code in the testing apps** (the owner, Nov 11 2026); the staff site's own 2-step rules are untouched. Who gets in (enforced by database RLS, helper `testing_can_read(school)`):

| Role (staff site) | Inverness app | Hoover app |
|---|---|---|
| Owner | full use | full use (sees only Hoover data inside it) |
| Head instructor with schools = Inverness | full use | refused |
| Head instructor with schools = Hoover | refused | full use |
| Head instructor with no school assigned | nothing | nothing |
| Administrator / staff / anyone else | nothing (unless added to `testing_viewers` for that school = read-only) | same |
| Not signed in | nothing | nothing |

"Full use" = import, add/edit/delete manual students, change time, groups, grades, notes. Head-instructor school assignment lives on the staff site
(`profiles.schools`, owner-only); this app only reads it. Every table has a `school` column; imports, dedup and groups are per school.
The school of a deployment is set by `site/js/school.js`, which `tools/deploy.sh <Inverness|Hoover>` generates. That script deploys to the school's own Pages project (`<school>-testing`, production) and also to the legacy `staff-example` preview branch of the same name.


## World Class Dojang hub (Nov 11 2026)

Login-protected home page at https://example.com (and www) so the owner and head instructors can pick which app to open. Hosted as its own Cloudflare Pages project (`dojang-hub`, production only; never the staff site). Source is in `hub/`. Deploy with `tools/deploy.sh Hub`. Live now at https://dojang-example.pages.dev until the GoDaddy DNS records are added.

Sign in is the same staff-site login + Turnstile as the testing apps (no 2-step). Who gets in is decided by `testing_my_schools()`:

| Role | What they see |
|---|---|
| Owner | Inverness Testing, Hoover Testing, Kumdo Testing, Black Belt Level Testing, and a link to the World Class Staff site |
| Head instructor (Inverness) | Inverness Testing, Kumdo, BBL, and the staff site (not Hoover Testing) |
| Head instructor (Hoover) | Hoover Testing, Kumdo, BBL, and the staff site (not Inverness Testing) |
| Administrator / staff / anyone else | refused (no glimpse of the app list) |
| Not signed in | login only |

The staff link is a plain outbound link to https://staff.example.com (the real staff site, with its own 2-step). It is not a copy of the staff app and does not share a sign-in session with it. Each testing app still has its own sign-in; after picking an app you may need to sign in once more there.

## Stack (same as the staff site)
- Static HTML/CSS/JS in `site/` (no build step), hosted on Cloudflare Pages.
- Supabase project `staff-example` (same Auth, same owner account). New tables are all prefixed `testing_`:
  `supabase/testing_schema.sql` (idempotent: tables, RLS, `testing_import()` function).
- Access = `testing_can_read(school)` (owner, or head instructor whose `profiles.schools` has that school; read from the staff `profiles` table by `testing_my_schools()`, no 2-step/aal2 check). Anonymous and every other role get nothing.
  `testing_viewers` (user_id + school; empty) is the switch for READ-ONLY access later.
- Hosting: each school is its own Cloudflare Pages project (`inverness-testing`, `hoover-testing`) so custom domains on GoDaddy DNS
  can point at production, not at the staff site. Custom domains are `https://<school>-testing.example.com`.
  The staff site (branch `main` of `staff-example`, staff.example.com) is not touched. Legacy preview URLs on
  `*.staff-example.pages.dev` are still deployed for existing bookmarks.
- Sign-in CAPTCHA: the staff Turnstile widget "World Class Staff". Add `example.com` under Hostname Management
  (Cloudflare > Turnstile > World Class Staff); that also covers later subdomains such as bbl-testing, kumdo-testing, and dan-prep.

## Files
```
site/index.html, _headers (CSP etc.), manifest.webmanifest, robots.txt, assets/, icons/, css/app.css
site/js/config.js        Supabase URL + public key, Turnstile site key, idle sign-out hours (all public values)
site/js/belts.js         BELT ORDER, belt colors, TIME SLOTS, mapping of the form's time answer, sort rule  <- edit to change those
site/js/csv.js           CSV parser + column mapping (headers matched by their first words)
site/js/store.js         data layer: load, one write path for progress (queued on the device, retries offline), groups, import call
site/js/auth.js          sign-in (Turnstile) + 2-step code + idle sign-out
site/js/parts.js         belt chip, A/B/C buttons, answers block
site/js/view-overview.js time tabs   | view-groups.js board + details sheet | view-review.js read-only | view-import.js CSV import
site/js/app.js           shell, tabs, router
supabase/testing_schema.sql
hub/                     World Class Dojang login hub (app picker)
tools/deploy.sh          deploy to Cloudflare Pages (wrangler 4 + OAuth login); tools/serve.py local static server
tests/                   live checks (Playwright, headed Chrome because Turnstile blocks headless); see below
data/                    the first CSV (contains student data: keep private)
screenshots/
```

## Data rules
- `testing_students` = what the form says. Only `testing_import()` writes it. Key = lower(first last) + `|` + lower(email).
- Repeated sign-ups in one file: the latest "Completed On" wins. A file older than what is stored never rolls data back.
- The import refreshes belt, age, belt size, payment, time slot, answers. It NEVER touches `testing_progress`
  (group, board position, A/B/C grades, notes), `testing_groups`.
- A student appears in at most one group (`testing_progress.group_id`).
- Students missing from a newer CSV are kept (nothing is deleted by an import).
- Order everywhere: lowest belt first, then youngest, then name (`TA_BELTS.compareStudents`). Unknown belts sort last and show a red "?" chip.

## Adding things
- New grade area: add a column to `testing_progress` (+ check constraint) and a row in `GRADES` in `parts.js`.
- New belt or different order: `belts.js` only.
- New time slot: `SLOTS` in `belts.js` AND the `check (slot in (...))` constraints in the schema.
- Instructor access: add their Supabase user to `testing_viewers`; they only get `site` read screens (Instructor Review), writes stay owner-only.

## Tests (against the live site, temp owner login, nothing emailed)
`tests/stage_a_enroll.py` (sign-in, 2-step), `stage_b_import.py` (import 81 -> 80, re-import 0 added), `stage_c_ui.py` (sorting, groups, drag, grades, notes, reload persistence, read-only review),
`stage_d_upsert.py` (update/dedupe/old-file/offline queue/anonymous refused), `stage_e_restore.py`, `stage_g_manual.py` (manual students), `stage_h1_enroll.py` + `stage_h2_schools.py` (per-school roles: owner, two head instructors, administrator, anonymous, direct cross-school attacks), `shots*.py` (screenshots), `stage_n_hub.py` (World Class Dojang login hub: signed-out blocked, owner sees all four apps plus the staff site, heads only see their own TKD app, administrator refused).
Temp users: create head_inv/head_hoo/other/owner logins by SQL (example.com addresses, nothing sent), keep creds in /path/to/secrets/testing-temp-users.json, delete them after (demote the temp owner first: the staff guard refuses to delete owners).
RLS was also checked in SQL for: no-profile user, owner without 2-step, owner with 2-step.


## Testing days (Nov 11 2026)
`testing_days` (school, name, event_date, status active|archived). Students, groups, imports (and, through the student, progress: grades, notes, board
positions, time changes) carry `day_id`. One ACTIVE day per school (partial unique index); the app opens on it. `testing_new_day()` / `testing_archive_day()`
(owner + that school's head) are the only way to change days. Archived days are read-only in RLS and in the functions (`testing_day_open()`), and in the UI
(view, groups, Instructor Review, Print). A new day is empty; dedup is per day. The original Inverness data became the day "November 2026".
Hoover has no day until someone starts one (the app shows a "Start testing day" screen).
Testing time: `testing_progress.slot_override` (any student; survives imports). Dropdown on every row, board block and Details sheet, plus bulk "Change time".
Migration: `supabase/testing_schema.sql` is idempotent and upgrades an older database in place.

## Fee box, belt correction, block sizes (Nov 11 2026, migration `supabase/migration_fee_belt.sql`)
- **Fee ran/received**: checkbox under the payment text on every row, in the Details sheet, on each board block ("Fee"), and as a line in Instructor Review / print. Stored on `testing_progress.fee_done`; a trigger stamps `fee_by`, `fee_by_name`, `fee_at` from the signed-in user (clients can't fake it). Shown as "by First, Nov 11, 4:10 PM CT".
- **Belt correction**: belt dropdown in a row's expanded details and in the Details sheet. Stored as `testing_progress.belt_override` (picking the signed-up belt clears it). Swatch, sorting and counts use it; an "EDITED" tag shows the signed-up belt on hover.
- Both live on the progress row, which CSV import never touches, so re-imports keep them. Same RLS as grades (school's heads + owner, active day only).
- **Block size / spacing**: "Block size" (Small 224px / Medium 264px default / Large 320px) and "Spacing" (Tight / Normal / Roomy) on each group page, saved per device in localStorage `wctkd-testing-board`. Positions are stored in Large-size units so blocks keep their layout at any size.
- Tests: `tests/stage_j_fee_belt_board.py` (temp students + temp group on Hoover), `tests/stage_j2_readonly.py`, screenshots `tests/shots_j.py`.

## Instructor Review clusters (Nov 11 2026, UI only, no schema change)
- `site/js/view-review.js`: KEY cluster "All groups combined" first (groups only; ungrouped never counted), then one cluster per testing group (sorted by time, then name), then an "Ungrouped · <time>" cluster per time.
- Collapsed: per aspect A/B/C counts, "N ungraded" (members with no grade for that aspect), a bar, and avg letter (A=3, B=2, C=1, mean ≥2.5 → A, ≥1.5 → B, else C). Notes summary: "X of Y students have notes" + the first sentence (≤90 chars) of the first 3 notes (4 on the key), "+N more".
- Expanded group/ungrouped: each student with belt, age, time, fee line, grade pills and full note. Expanded key: rollup table by group (stacked cards on phone); tapping a group opens its cluster.
- Toolbar: time filter, Ungrouped (only with notes/grades | everyone), Expand all, Collapse all, Print (prints clusters as shown, key first). Read-only, no writes.
- Test: `tests/stage_k_review.py`.

## Kumdo testing app (Nov 11 2026) — `tools/deploy.sh Kumdo`
- URL: https://kumdo-testing.example.com (Cloudflare Pages project `kumdo-testing`, production branch `main`; also https://kumdo-example.pages.dev).
  Never deployed to the `staff-example` project. DNS: GoDaddy CNAME `kumdo-testing` -> `kumdo-example.pages.dev` (added by the owner).
- Same code as the TKD apps; `site/js/program.js` switches on `TA_SCHOOL === 'Kumdo'`: title "Kumdo Testing", sash wording, one testing time
  (no time tabs / time control / time filter; every student has slot ''), grade labels Form / Gyukkum/Partner Defenses / Sparring / Dynamic Cut,
  Kumdo CSV columns and answer labels. Sashes (low to high) are in `belts.js` (SASHES).
- Data: the same `testing_*` tables with school = 'Kumdo' (`supabase/migration_kumdo.sql`: school checks widened; `testing_my_schools()` gives
  the owner Inverness+Hoover+Kumdo and every head instructor their assigned TKD school(s) + Kumdo). Grade columns are reused:
  grade_forms=Form, grade_defense=Gyukkum/Partner Defenses, grade_sparring=Sparring, grade_breaking=Dynamic Cut. Sash = belt / belt_override.
- Kumdo CSV mapping: first/last/email = "Participant Student First Name" / "Participant Last Name" / "Participant Email Address", age, sash = "Select your
  current Kumdo Level", enjoy, challenge, goal = "Are you planning to continue…", parent_note = "You are welcome to give us some feedback…".
- Test: `tests/stage_l_kumdo.py` (lib.py serves the custom hostname from kumdo-example.pages.dev until the CNAME exists).

## Black Belt Level Testing (shared app) — https://bbl-testing.example.com

One app for Inverness **and** Hoover black belts (`school = 'BBL'`, each student carries `home_school`).
Deploy: `tools/deploy.sh BBL` → Pages project `bbl-testing` (production `main` only; never the staff-example project).
Custom domain needs the GoDaddy CNAME `bbl-testing` → `bbl-example.pages.dev` (until then use https://bbl-example.pages.dev; sign-in's Turnstile check only passes on example.com hosts).

- **Who:** owner and head instructors of either school (no 2-step on this app). Administrators / staff are refused.
- **Times:** six tabs (4:00, 4:45, 5:30, 6:15, 7:00, 7:45 pm) plus **No time** for students who left the time blank or said they can't make the date; move them with the time dropdown.
- **Levels:** the 43 official levels (1st Dan Level 0 – No Tip … 4th Dan Level 12 – Black & Black Tips), black swatch with tip colours; spelling variants in the export ("and"/"&", Tip/Tips, missing dash) are tidied on import. Level corrections show **EDITED** and are kept on re-import.
- **Grades:** Forms · Striking/Self-defense · Sparring · Breaking. Details show the payment answer and the **Reflection**.
- **School:** tag on every row / block / details / review row; "Both schools / Inverness only / Hoover only" filter on the time tabs and Instructor Review; Add student requires a school.
- **Import:** accepts both the Inverness and the Hoover form exports; the school is auto-detected from the headers (and can be changed). Same rules as TKD: dedupe on first + last + email, never overwrites grades/notes/groups/fee/overrides, never deletes.
- Schema: `supabase/migration_bbl.sql` (additive: widened checks, `home_school` column, updated `testing_import` / `testing_save_student` / `testing_my_schools`).
- Live check: `tests/stage_m_bbl.py` (52 checks; fixtures in `data/` are gitignored).

## "Showed" checkbox (Nov 12 2026, migration `supabase/migration_showed.sql`) — all four apps
- Small **Showed** checkbox directly under each student's name: time-tab / Students rows, every board block, and the Details sheet (all copies on screen stay in step). Instructor Review shows it read-only ("✓ Showed" / "☐ Not marked showed") under the name. The time-tab header counts "N showed". Brand red when checked.
- Stored on `testing_progress.showed boolean not null default false` (additive). Same RLS as grades/fee (owner + that school's heads, active day only; archived days read-only; anon has no access).
- `testing_import()` never touches `testing_progress`, so imports can't overwrite or clear it (a forged `showed` key in an import row is ignored); new students start unchecked. Archiving a day keeps the values.
- Ticking it on a board block never starts a drag (pointerdown stopped on the label).
- Tests: `tests/stage_o_showed_db.py` (real database, all four schools, one rolled-back transaction per school, impersonating the owner through RLS: nothing is left behind), `tests/stage_o_showed_ui.py` (live deployed code of all four apps in headed Chrome, Supabase answered by an in-memory fake with fake students; no staff login created). Screenshots `screenshots/showed-*.png`.
