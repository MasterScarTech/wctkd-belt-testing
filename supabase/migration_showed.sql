-- ---------- "Showed" checkbox under each student's name (Nov 12 2026, additive) ----------
-- Lives on testing_progress like the fee box, so the same RLS applies (owner + that school's heads, active day only)
-- and CSV import (testing_import) never touches it: re-imports can't overwrite or clear it. Archiving a day keeps it.
alter table public.testing_progress add column if not exists showed boolean not null default false;
comment on column public.testing_progress.showed is 'Student showed up for testing (checkbox under the name). Never written by imports.';
