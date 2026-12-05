# WCTKD Belt Testing (showcase copy)

A private web app for running **belt testing day** at a two-location martial arts school: who is testing, at what time, in which group, and how each student graded.

> Built with Grok Bot. This is a sanitized showcase copy: no keys, no student data, fresh git history. All hostnames, keys and IDs are placeholders (see `.env.example`). Test data in `tests/` is fictional.

## The problem
Testing day used to mean a form export, a printed list and scribbled grades. Students need to be grouped by time slot and belt, instructors need a board they can drag around on a tablet, grades must save even when gym Wi-Fi drops, and each location must only ever see its own students.

## What it does
- **Students by testing time**, sorted by belt order and time slot.
- **Named testing groups** on a draggable board.
- **One-tap A/B/C grades** and notes, saved through an offline-tolerant write queue that retries on reconnect.
- **CSV import that never duplicates:** headers are matched by their first words, existing students update in place, and re-importing is safe.
- **Manual students**, testing days with archive and restore, fee-paid and belt-size fields, and a read-only instructor view.
- **Two completely separate apps, one per school** (Inverness and Hoover), generated from one codebase by `tools/deploy.sh <School>`. Variants for Kumdo and Black Belt Level testing reuse the same engine (`site/js/program.js`).
- **A login hub** (`hub/`) where the owner and head instructors pick which app to open.
- **Access control in the database:** owner sees all; a head instructor sees only their assigned school; everyone else gets nothing, enforced by Row Level Security. Same staff login and Turnstile CAPTCHA as the school's other tools.

## Stack
Static HTML/CSS/vanilla JS (`site/`, `hub/`, no build step) on Cloudflare Pages (one project per school); Supabase Postgres + RLS + Auth (`supabase/testing_schema.sql` and migrations, `testing_import()` function); Python + Playwright tests (`tests/`).

## Layout
```
site/        the testing app (js/belts.js holds belt order and time slots)
hub/         login hub / app picker
supabase/    testing_schema.sql and migrations
tests/       Playwright integration tests (reference; need your own Supabase project)
tools/       deploy.sh, serve.py
docs/        OPERATIONS.md (original operations README)
```

## Run it yourself
1. Apply `supabase/testing_schema.sql` and the migrations to a Supabase project with a `profiles` table (roles, schools).
2. Put your project URL, publishable key and Turnstile site key in `site/js/config.js` and `hub/js/config.js`.
3. `tools/serve.py` to try it locally, or `tools/deploy.sh Inverness` to publish one school's app.

## Provenance
Built by the school owner (6th degree black belt, 28 years teaching) with Grok Bot.
