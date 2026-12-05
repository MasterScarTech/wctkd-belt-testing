-- Migration (live project): one app per school. Existing rows (all Inverness) are backfilled; testing_viewers was empty.
alter table public.testing_students add column if not exists school text;
alter table public.testing_groups   add column if not exists school text;
alter table public.testing_progress add column if not exists school text;
alter table public.testing_imports  add column if not exists school text;
update public.testing_students set school = 'Inverness' where school is null;
update public.testing_groups   set school = 'Inverness' where school is null;
update public.testing_imports  set school = 'Inverness' where school is null;
update public.testing_progress p set school = s.school from public.testing_students s where s.id = p.student_id and p.school is null;
alter table public.testing_students alter column school set not null;
alter table public.testing_groups   alter column school set not null;
alter table public.testing_progress alter column school set not null;
alter table public.testing_imports  alter column school set not null;
do $$ declare t text; begin
  foreach t in array array['testing_students', 'testing_groups', 'testing_progress', 'testing_imports'] loop
    if not exists (select 1 from pg_constraint where conname = t || '_school_check') then
      execute format('alter table public.%I add constraint %I check (school in (''Inverness'', ''Hoover''))', t, t || '_school_check');
    end if;
  end loop;
  alter table public.testing_students drop constraint if exists testing_students_student_key_key;
  alter table public.testing_groups   drop constraint if exists testing_groups_name_key;
  if not exists (select 1 from pg_constraint where conname = 'testing_students_school_key_uq') then
    alter table public.testing_students add constraint testing_students_school_key_uq unique (school, student_key); end if;
  if not exists (select 1 from pg_constraint where conname = 'testing_groups_school_name_uq') then
    alter table public.testing_groups add constraint testing_groups_school_name_uq unique (school, name); end if;
  if not exists (select 1 from pg_constraint where conname = 'testing_groups_school_id_uq') then
    alter table public.testing_groups add constraint testing_groups_school_id_uq unique (school, id); end if;
end $$;
drop table if exists public.testing_viewers;   -- empty; recreated below with a school column

-- World Class Belt Testing app (Inverness and Hoover): tables, RLS and the server functions.
-- Idempotent. Lives in the same Supabase project as the staff site (staff-example) but touches NONE of
-- its tables: everything here is prefixed `testing_`. It only READS the staff site's role/school data through
-- public.wct_my_schools() (owner = Inverness + Hoover; head instructor = the schools the owner assigned to their
-- account in the staff site; everyone else = none; the 2-step rule for owners/head instructors is built in).
--
-- Each school is a completely separate app (own URL) over strictly partitioned rows: every table carries `school`,
-- every policy and function checks it, unique keys are per school, and an import only ever touches its own school.
--
-- Tables
--   testing_students   what the sign-up form says (or added by hand: manual = true). Written only by the server functions.
--   testing_groups     named groups, each tied to a time slot. Several per slot. Names are unique per school.
--   testing_progress   everything the school's staff add: group, board position, A/B/C grades, notes. The import never touches it.
--   testing_imports    one row per import (counts + time).
--   testing_viewers    EMPTY on purpose. (user_id, school) here = READ-ONLY access to that one school (see testing_can_read()).
-- Access: owner = both schools (each app only ever asks for its own), head instructor = own school(s) with full use,
-- viewers = read-only for their school, anonymous and everyone else = nothing.

create extension if not exists pgcrypto;

create table if not exists public.testing_students (
  id            uuid primary key default gen_random_uuid(),
  school        text not null check (school in ('Inverness', 'Hoover')),
  student_key   text not null,                     -- lower(first) + ' ' + lower(last) + '|' + lower(email), whitespace collapsed
  first_name    text not null,
  last_name     text not null,
  email         text not null default '',
  phone         text not null default '',
  belt          text not null default '',          -- raw text from the form; the app maps it to the belt order
  belt_size     text not null default '',
  age           integer,
  fee_method    text not null default '',
  enjoy         text not null default '',
  challenge     text not null default '',
  goal          text not null default '',
  parent_note   text not null default '',
  slot          text not null default '' check (slot in ('', '4pm', '5pm', '6pm', '7pm', 'makeup')),
  slot_raw      text not null default '',
  completed_on  timestamp,                         -- form time as written (Chicago wall clock), used to keep the latest sign-up
  manual        boolean not null default false,    -- added by hand (no sign-up). The import never overwrites a manual record's time slot
  first_imported_at timestamptz not null default now(),
  last_imported_at  timestamptz not null default now(),
  last_changed_at   timestamptz not null default now(),
  unique (school, student_key)
);

create table if not exists public.testing_groups (
  id         uuid primary key default gen_random_uuid(),
  school     text not null check (school in ('Inverness', 'Hoover')),
  name       text not null check (length(trim(name)) > 0),
  slot       text not null default '' check (slot in ('', '4pm', '5pm', '6pm', '7pm', 'makeup')),
  sort       integer not null default 0,
  created_at timestamptz not null default now(),
  unique (school, name),
  unique (school, id)
);

create table if not exists public.testing_progress (
  student_id      uuid primary key references public.testing_students(id) on delete cascade,
  school          text not null check (school in ('Inverness', 'Hoover')),   -- always copied from the student by a trigger
  group_id        uuid references public.testing_groups(id) on delete set null,
  board_x         integer,
  board_y         integer,
  grade_forms     text check (grade_forms    in ('A', 'B', 'C')),
  grade_defense   text check (grade_defense  in ('A', 'B', 'C')),
  grade_sparring  text check (grade_sparring in ('A', 'B', 'C')),
  grade_breaking  text check (grade_breaking in ('A', 'B', 'C')),
  notes           text not null default '',
  updated_at      timestamptz not null default now(),
  updated_by      uuid default auth.uid()
);
create index if not exists testing_progress_group_idx on public.testing_progress(group_id);
create index if not exists testing_progress_school_idx on public.testing_progress(school);

create table if not exists public.testing_imports (
  id            bigserial primary key,
  school        text not null check (school in ('Inverness', 'Hoover')),
  imported_at   timestamptz not null default now(),
  imported_by   uuid default auth.uid(),
  file_name     text not null default '',
  rows_in_file  integer not null,
  unique_in_file integer not null,
  added         integer not null,
  updated       integer not null,
  unchanged     integer not null
);

create table if not exists public.testing_viewers (
  user_id  uuid not null references auth.users(id) on delete cascade,
  school   text not null check (school in ('Inverness', 'Hoover')),
  note     text not null default '',
  added_at timestamptz not null default now(),
  primary key (user_id, school)
);

-- ---------- access helpers ----------
-- Full use of one school: owner (both), head instructor (own school(s)). Uses the staff site's own rule, 2-step included.
create or replace function public.testing_school_ok(p_school text) returns boolean
  language sql stable security definer set search_path = public as $$
  select coalesce(p_school = any (public.wct_my_schools()), false);
$$;
-- Reading one school: full users plus read-only viewers of that school.
create or replace function public.testing_can_read(p_school text) returns boolean
  language sql stable security definer set search_path = public as $$
  select public.testing_school_ok(p_school)
      or exists (select 1 from public.testing_viewers v where v.user_id = auth.uid() and v.school = p_school);
$$;

create or replace function public.testing_touch() returns trigger language plpgsql as $$
begin new.updated_at := now(); new.updated_by := auth.uid(); return new; end $$;
drop trigger if exists testing_progress_touch on public.testing_progress;
create trigger testing_progress_touch before insert or update on public.testing_progress
  for each row execute function public.testing_touch();

-- A progress row belongs to its student's school, and a student can only be put in a group of the same school.
create or replace function public.testing_progress_school() returns trigger language plpgsql set search_path = public as $$
declare v_school text;
begin
  select school into v_school from public.testing_students where id = new.student_id;
  if v_school is null then raise exception 'Unknown student'; end if;
  new.school := v_school;
  if new.group_id is not null and not exists (select 1 from public.testing_groups g where g.id = new.group_id and g.school = v_school) then
    raise exception 'That group belongs to another school';
  end if;
  return new;
end $$;
drop trigger if exists testing_progress_school on public.testing_progress;
create trigger testing_progress_school before insert or update on public.testing_progress
  for each row execute function public.testing_progress_school();

-- ---------- RLS ----------
alter table public.testing_students enable row level security;
alter table public.testing_groups   enable row level security;
alter table public.testing_progress enable row level security;
alter table public.testing_imports  enable row level security;
alter table public.testing_viewers  enable row level security;

revoke all on public.testing_students, public.testing_groups, public.testing_progress, public.testing_imports, public.testing_viewers from anon, authenticated;
grant select on public.testing_students, public.testing_imports to authenticated;     -- students/imports are written only by the server functions
grant select, insert, update, delete on public.testing_groups, public.testing_progress to authenticated;
grant select on public.testing_viewers to authenticated;

do $$ declare t text; begin
  foreach t in array array['testing_students', 'testing_groups', 'testing_progress', 'testing_imports', 'testing_viewers'] loop
    execute format('drop policy if exists %I on public.%I', t || '_read', t);
    execute format('drop policy if exists %I on public.%I', t || '_write', t);
  end loop;
end $$;
create policy testing_students_read on public.testing_students for select to authenticated using (public.testing_can_read(school));
create policy testing_groups_read   on public.testing_groups   for select to authenticated using (public.testing_can_read(school));
create policy testing_progress_read on public.testing_progress for select to authenticated using (public.testing_can_read(school));
create policy testing_imports_read  on public.testing_imports  for select to authenticated using (public.testing_can_read(school));
create policy testing_viewers_read  on public.testing_viewers  for select to authenticated using (public.wct_is_owner());
create policy testing_groups_write   on public.testing_groups   for all to authenticated using (public.testing_school_ok(school)) with check (public.testing_school_ok(school));
create policy testing_progress_write on public.testing_progress for all to authenticated using (public.testing_school_ok(school)) with check (public.testing_school_ok(school));

-- ---------- CSV import ----------
-- p_school: the school whose app is importing; nothing outside it is read or written.
-- p_rows: JSON array, one object per CSV row, already trimmed by the app:
--   first, last, email, phone, belt, belt_size, age, fee, enjoy, challenge, goal, parent, slot, slot_raw, completed_on (ISO, no zone)
-- Upsert rules: key = lower(first last)|lower(email). Duplicates inside the file: the latest completed_on wins.
-- Existing student: form fields refresh only if this sign-up is as new as (or newer than) the stored one. Never touches testing_progress.
-- Manual students (added by hand): a CSV row with the same name+email matches them like anyone else; a CSV row with the same NAME
-- matches a manual student who has NO email. Either way the manual record is updated in place (its key becomes the CSV key), grades/notes/groups
-- stay, and its time slot is never overwritten by the file (manual override).
create or replace function public.testing_import(p_school text, p_rows jsonb, p_file text default '') returns jsonb
  language plpgsql security definer set search_path = public as $$
declare
  v_total int; v_unique int; v_added int := 0; v_updated int := 0; v_unchanged int := 0; v_merged int := 0; v_at timestamptz := now();
  r record; e public.testing_students; v_found boolean; v_merge boolean; v_slot text; v_slot_raw text;
begin
  if not public.testing_school_ok(p_school) then raise exception 'No access to this school' using errcode = '42501'; end if;
  if jsonb_typeof(p_rows) <> 'array' then raise exception 'rows must be a JSON array'; end if;
  v_total := jsonb_array_length(p_rows);

  create temp table if not exists _ti_rows (like public.testing_students including defaults) on commit drop;
  truncate _ti_rows;
  insert into _ti_rows (school, student_key, first_name, last_name, email, phone, belt, belt_size, age, fee_method, enjoy, challenge, goal, parent_note, slot, slot_raw, completed_on)
  select distinct on (k)
         p_school, k, f, l, em, ph, bt, bs, nullif(x->>'age', '')::int, fee, en, ch, go, pa, coalesce(nullif(x->>'slot', ''), ''), coalesce(x->>'slot_raw', ''), nullif(x->>'completed_on', '')::timestamp
  from (
    select x,
           lower(regexp_replace(trim(coalesce(x->>'first', '')), '\s+', ' ', 'g')) || ' ' || lower(regexp_replace(trim(coalesce(x->>'last', '')), '\s+', ' ', 'g'))
             || '|' || lower(trim(coalesce(x->>'email', ''))) as k,
           trim(coalesce(x->>'first', '')) f, trim(coalesce(x->>'last', '')) l, trim(coalesce(x->>'email', '')) em, trim(coalesce(x->>'phone', '')) ph,
           trim(coalesce(x->>'belt', '')) bt, trim(coalesce(x->>'belt_size', '')) bs, trim(coalesce(x->>'fee', '')) fee,
           trim(coalesce(x->>'enjoy', '')) en, trim(coalesce(x->>'challenge', '')) ch, trim(coalesce(x->>'goal', '')) go, trim(coalesce(x->>'parent', '')) pa
    from jsonb_array_elements(p_rows) x
  ) s
  where trim(f) <> '' or trim(l) <> ''
  order by k, nullif(x->>'completed_on', '')::timestamp desc nulls last;
  select count(*) into v_unique from _ti_rows;

  for r in select * from _ti_rows loop
    v_merge := false;
    select * into e from public.testing_students where school = p_school and student_key = r.student_key;
    v_found := found;
    if not v_found and split_part(r.student_key, '|', 2) <> '' then
      -- same name as a manual student who has no email: this is that student's real sign-up
      select * into e from public.testing_students
       where school = p_school and manual and email = '' and split_part(student_key, '|', 1) = split_part(r.student_key, '|', 1)
       order by first_imported_at limit 1;
      v_found := found; v_merge := v_found;
    end if;
    if not v_found then
      insert into public.testing_students (school, student_key, first_name, last_name, email, phone, belt, belt_size, age, fee_method, enjoy, challenge, goal, parent_note, slot, slot_raw, completed_on, first_imported_at, last_imported_at, last_changed_at)
      values (p_school, r.student_key, r.first_name, r.last_name, r.email, r.phone, r.belt, r.belt_size, r.age, r.fee_method, r.enjoy, r.challenge, r.goal, r.parent_note, r.slot, r.slot_raw, r.completed_on, v_at, v_at, v_at);
      v_added := v_added + 1;
    else
      v_slot := case when e.manual then e.slot else r.slot end;           -- a manual time is never overwritten by the file
      v_slot_raw := case when e.manual then e.slot_raw else r.slot_raw end;
      if v_merge or (
           (e.completed_on is null or r.completed_on is null or r.completed_on >= e.completed_on)
           and (e.first_name, e.last_name, e.email, e.phone, e.belt, e.belt_size, e.age, e.fee_method, e.enjoy, e.challenge, e.goal, e.parent_note, e.slot, e.slot_raw, e.completed_on)
               is distinct from
               (r.first_name, r.last_name, r.email, r.phone, r.belt, r.belt_size, r.age, r.fee_method, r.enjoy, r.challenge, r.goal, r.parent_note, v_slot, v_slot_raw, r.completed_on)) then
        update public.testing_students set student_key = r.student_key, first_name = r.first_name, last_name = r.last_name, email = r.email, phone = r.phone, belt = r.belt,
          belt_size = r.belt_size, age = r.age, fee_method = r.fee_method, enjoy = r.enjoy, challenge = r.challenge, goal = r.goal,
          parent_note = r.parent_note, slot = v_slot, slot_raw = v_slot_raw, completed_on = r.completed_on, last_imported_at = v_at, last_changed_at = v_at
        where id = e.id;
        v_updated := v_updated + 1; if v_merge then v_merged := v_merged + 1; end if;
      else
        update public.testing_students set last_imported_at = v_at where id = e.id;
        v_unchanged := v_unchanged + 1;
      end if;
    end if;
  end loop;

  insert into public.testing_imports (school, imported_at, file_name, rows_in_file, unique_in_file, added, updated, unchanged)
  values (p_school, v_at, left(coalesce(p_file, ''), 200), v_total, v_unique, v_added, v_updated, v_unchanged);
  return jsonb_build_object('rows_in_file', v_total, 'unique_in_file', v_unique, 'duplicates_in_file', v_total - v_unique,
                            'added', v_added, 'updated', v_updated, 'unchanged', v_unchanged, 'merged_manual', v_merged, 'imported_at', v_at);
end $$;
revoke all on function public.testing_import(text, jsonb, text) from public, anon;
grant execute on function public.testing_import(text, jsonb, text) to authenticated;

-- ---------- manual students (the school's own staff) ----------
-- p_school: the app's school (add) / must match the student's school (edit). p: { first, last, belt, age, belt_size, slot, email, phone, fee }. p_id null = add, else edit (manual students only).
create or replace function public.testing_save_student(p_school text, p_id uuid, p jsonb) returns public.testing_students
  language plpgsql security definer set search_path = public as $$
declare
  f text := regexp_replace(trim(coalesce(p->>'first', '')), '\s+', ' ', 'g'); l text := regexp_replace(trim(coalesce(p->>'last', '')), '\s+', ' ', 'g');
  em text := trim(coalesce(p->>'email', '')); k text; nm text; v_slot text := coalesce(nullif(trim(p->>'slot'), ''), '');
  v_age int := nullif(trim(coalesce(p->>'age', '')), '')::int; out public.testing_students;
begin
  if not public.testing_school_ok(p_school) then raise exception 'No access to this school' using errcode = '42501'; end if;
  if f = '' or l = '' then raise exception 'First and last name are required'; end if;
  if v_slot not in ('', '4pm', '5pm', '6pm', '7pm', 'makeup') then raise exception 'Unknown testing time'; end if;
  nm := lower(f) || ' ' || lower(l); k := nm || '|' || lower(em);
  -- same student already listed? (same name+email, or same name when either side has no email)
  if exists (select 1 from public.testing_students s
              where s.school = p_school and (p_id is null or s.id <> p_id) and split_part(s.student_key, '|', 1) = nm
                and (s.student_key = k or s.email = '' or em = '')) then
    raise exception 'That student is already in the list';
  end if;
  if p_id is null then
    insert into public.testing_students (school, student_key, first_name, last_name, email, phone, belt, belt_size, age, fee_method, slot, slot_raw, manual)
    values (p_school, k, f, l, em, trim(coalesce(p->>'phone', '')), trim(coalesce(p->>'belt', '')), trim(coalesce(p->>'belt_size', '')), v_age,
            trim(coalesce(p->>'fee', '')), v_slot, 'Added manually', true)
    returning * into out;
  else
    update public.testing_students set student_key = k, first_name = f, last_name = l, email = em, phone = trim(coalesce(p->>'phone', '')),
           belt = trim(coalesce(p->>'belt', '')), belt_size = trim(coalesce(p->>'belt_size', '')), age = v_age, fee_method = trim(coalesce(p->>'fee', '')),
           slot = v_slot, last_changed_at = now()
     where id = p_id and school = p_school and manual returning * into out;
    if not found then raise exception 'Only students added by hand can be edited'; end if;
  end if;
  return out;
end $$;

create or replace function public.testing_delete_student(p_id uuid) returns void
  language plpgsql security definer set search_path = public as $$
declare v_school text;
begin
  select school into v_school from public.testing_students where id = p_id;
  if v_school is null or not public.testing_school_ok(v_school) then raise exception 'No access to this student' using errcode = '42501'; end if;
  delete from public.testing_students where id = p_id and manual;     -- grades/notes/group row go with it (cascade)
  if not found then raise exception 'Only students added by hand can be deleted'; end if;
end $$;
revoke all on function public.testing_save_student(text, uuid, jsonb), public.testing_delete_student(uuid), public.testing_school_ok(text), public.testing_can_read(text) from public, anon;
grant execute on function public.testing_save_student(text, uuid, jsonb), public.testing_delete_student(uuid), public.testing_school_ok(text), public.testing_can_read(text) to authenticated;

-- old single-school functions (policies no longer use them)
drop function if exists public.testing_can_read();
drop function if exists public.testing_import(jsonb, text);
drop function if exists public.testing_save_student(uuid, jsonb);
