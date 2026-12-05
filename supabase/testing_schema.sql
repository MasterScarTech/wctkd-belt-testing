-- World Class Belt Testing app (Inverness and Hoover): tables, RLS and the server functions.
-- Idempotent. Lives in the same Supabase project as the staff site (staff-example) but touches NONE of
-- its tables: everything here is prefixed `testing_`. It only READS the staff site's profiles (role, schools).
--
-- Each school is a completely separate app (own URL) over strictly partitioned rows: every table carries `school`,
-- every policy and function checks it, and an import only ever touches its own school.
-- Each school's work lives in TESTING DAYS (events, e.g. "November 2026"): students, groups, grades, notes, time changes and imports
-- all belong to one testing day. One ACTIVE day per school; archiving makes a day read-only forever (enforced here, not just in the app).
-- 2-step (aal2) is NOT required by the testing apps (the owner, Nov 11 2026): password + Turnstile only. Access comes from the staff
-- site's profiles (owner / head instructor + schools), read through testing_my_schools(). The staff site's own 2-step rules are untouched.
--
-- Tables
--   testing_days       one row per testing day (name, date, active|archived).
--   testing_students   what the sign-up form says (or added by hand: manual = true). Written only by the server functions.
--   testing_groups     named groups, each tied to a time slot. Several per slot. Names are unique per school.
--   testing_progress   everything the school's staff add: group, board position, A/B/C grades, notes, testing-time override. The import never touches it.
--   testing_imports    one row per import (counts + time).
--   testing_viewers    EMPTY on purpose. (user_id, school) here = READ-ONLY access to that one school (see testing_can_read()).
-- Access: owner = both schools (each app only ever asks for its own), head instructor = own school(s) with full use,
-- viewers = read-only for their school, anonymous and everyone else = nothing.

create extension if not exists pgcrypto;

create table if not exists public.testing_days (
  id          uuid primary key default gen_random_uuid(),
  school      text not null check (school in ('Inverness', 'Hoover', 'Kumdo')),
  name        text not null check (length(trim(name)) > 0),
  event_date  date,
  status      text not null default 'active' check (status in ('active', 'archived')),
  created_at  timestamptz not null default now(),
  created_by  uuid default auth.uid(),
  archived_at timestamptz,
  archived_by uuid,
  unique (school, name),
  unique (school, id)
);
create unique index if not exists testing_days_one_active on public.testing_days (school) where status = 'active';

create table if not exists public.testing_students (
  id            uuid primary key default gen_random_uuid(),
  school        text not null check (school in ('Inverness', 'Hoover', 'Kumdo')),
  day_id        uuid,                              -- the testing day this student belongs to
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
  last_changed_at   timestamptz not null default now()
);

create table if not exists public.testing_groups (
  id         uuid primary key default gen_random_uuid(),
  school     text not null check (school in ('Inverness', 'Hoover', 'Kumdo')),
  day_id     uuid,
  name       text not null check (length(trim(name)) > 0),
  slot       text not null default '' check (slot in ('', '4pm', '5pm', '6pm', '7pm', 'makeup')),
  sort       integer not null default 0,
  created_at timestamptz not null default now()
);

create table if not exists public.testing_progress (
  student_id      uuid primary key references public.testing_students(id) on delete cascade,
  school          text not null check (school in ('Inverness', 'Hoover', 'Kumdo')),   -- always copied from the student by a trigger
  day_id          uuid,                                                      -- ditto
  slot_override   text check (slot_override in ('4pm', '5pm', '6pm', '7pm', 'makeup')),  -- testing time changed in the app (null = as signed up)
  belt_override   text check (belt_override is null or length(trim(belt_override)) between 1 and 60),  -- belt corrected in the app (null = as signed up)
  fee_done        boolean not null default false,                            -- "Fee ran/received" checkbox
  fee_by          uuid,                                                      -- who last changed it (set by trigger, never by the app)
  fee_by_name     text not null default '',
  fee_at          timestamptz,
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
  school        text not null check (school in ('Inverness', 'Hoover', 'Kumdo')),
  day_id        uuid,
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
  school   text not null check (school in ('Inverness', 'Hoover', 'Kumdo')),
  note     text not null default '',
  added_at timestamptz not null default now(),
  primary key (user_id, school)
);

-- ---------- access helpers ----------
-- Role/school data comes straight from the staff site's profiles table (read only). NO 2-step (aal2) rule here.
create or replace function public.testing_is_owner() returns boolean
  language sql stable security definer set search_path = public as $$
  select exists (select 1 from public.profiles p where p.id = auth.uid() and p.role = 'owner');
$$;
-- owner = Inverness, Hoover, Kumdo; head instructor = the TKD schools the owner assigned them on the staff site, plus Kumdo
-- (any head instructor may use the Kumdo app); everyone else = none.
create or replace function public.testing_my_schools() returns text[]
  language sql stable security definer set search_path = public as $$
  select coalesce((select case p.role when 'owner' then array['Inverness', 'Hoover', 'Kumdo']::text[]
                                      when 'head_instructor' then array_remove(coalesce(p.schools, '{}'::text[]), 'Kumdo') || array['Kumdo']::text[]
                                      else '{}'::text[] end
                     from public.profiles p where p.id = auth.uid()), '{}'::text[]);
$$;
-- Full use of one school: owner (both), head instructor (own school(s)).
create or replace function public.testing_school_ok(p_school text) returns boolean
  language sql stable security definer set search_path = public as $$
  select coalesce(p_school = any (public.testing_my_schools()), false);
$$;
-- Reading one school: full users plus read-only viewers of that school.
create or replace function public.testing_can_read(p_school text) returns boolean
  language sql stable security definer set search_path = public as $$
  select auth.uid() is not null and (public.testing_school_ok(p_school)
      or exists (select 1 from public.testing_viewers v where v.user_id = auth.uid() and v.school = p_school));
$$;
-- A testing day accepts changes only while it is the active one (archived days are read-only for everybody).
create or replace function public.testing_day_open(p_day uuid) returns boolean
  language sql stable security definer set search_path = public as $$
  select exists (select 1 from public.testing_days d where d.id = p_day and d.status = 'active');
$$;

create or replace function public.testing_touch() returns trigger language plpgsql as $$
begin new.updated_at := now(); new.updated_by := auth.uid(); return new; end $$;
drop trigger if exists testing_progress_touch on public.testing_progress;
create trigger testing_progress_touch before insert or update on public.testing_progress
  for each row execute function public.testing_touch();

-- A progress row belongs to its student's school and testing day, and a student can only be put in a group of the same day.
create or replace function public.testing_progress_school() returns trigger language plpgsql set search_path = public as $$
declare v_school text; v_day uuid;
begin
  select school, day_id into v_school, v_day from public.testing_students where id = new.student_id;
  if v_school is null then raise exception 'Unknown student'; end if;
  new.school := v_school; new.day_id := v_day;
  if new.group_id is not null and not exists (select 1 from public.testing_groups g where g.id = new.group_id and g.school = v_school and g.day_id = v_day) then
    raise exception 'That group belongs to another testing day or school';
  end if;
  return new;
end $$;
drop trigger if exists testing_progress_school on public.testing_progress;
create trigger testing_progress_school before insert or update on public.testing_progress
  for each row execute function public.testing_progress_school();

-- ---------- upgrade from the one-day-per-school version (safe to re-run) ----------
alter table public.testing_students add column if not exists day_id uuid;
alter table public.testing_groups   add column if not exists day_id uuid;
alter table public.testing_imports  add column if not exists day_id uuid;
alter table public.testing_progress add column if not exists day_id uuid;
alter table public.testing_progress add column if not exists slot_override text;
do $$ begin
  if not exists (select 1 from pg_constraint where conname = 'testing_progress_slot_override_check') then
    alter table public.testing_progress add constraint testing_progress_slot_override_check check (slot_override in ('4pm', '5pm', '6pm', '7pm', 'makeup'));
  end if;
end $$;
-- Anything entered before testing days existed becomes that school's first testing day, "November 2026", still active.
do $$ declare sc text; d uuid; begin
  foreach sc in array array['Inverness', 'Hoover'] loop
    if exists (select 1 from public.testing_students where school = sc and day_id is null)
       or exists (select 1 from public.testing_groups where school = sc and day_id is null)
       or exists (select 1 from public.testing_imports where school = sc and day_id is null) then
      select id into d from public.testing_days where school = sc and name = 'November 2026';
      if d is null then insert into public.testing_days (school, name, status) values (sc, 'November 2026', 'active') returning id into d; end if;
      update public.testing_students set day_id = d where school = sc and day_id is null;
      update public.testing_groups   set day_id = d where school = sc and day_id is null;
      update public.testing_imports  set day_id = d where school = sc and day_id is null;
    end if;
  end loop;
end $$;
alter table public.testing_progress disable trigger testing_progress_touch;   -- keep updated_at / updated_by exactly as they were
update public.testing_progress p set day_id = s.day_id from public.testing_students s where s.id = p.student_id and p.day_id is null;
alter table public.testing_progress enable trigger testing_progress_touch;
alter table public.testing_students alter column day_id set not null;
alter table public.testing_groups   alter column day_id set not null;
alter table public.testing_imports  alter column day_id set not null;
alter table public.testing_progress alter column day_id set not null;
-- keys are per testing day now (the same student can be in a later day)
alter table public.testing_students drop constraint if exists testing_students_school_student_key_key;
alter table public.testing_groups   drop constraint if exists testing_groups_school_name_key;
alter table public.testing_students drop constraint if exists testing_students_school_key_uq;   -- (earlier versions named them this way)
alter table public.testing_groups   drop constraint if exists testing_groups_school_name_uq;
create unique index if not exists testing_students_day_key on public.testing_students (day_id, student_key);
create unique index if not exists testing_groups_day_name  on public.testing_groups (day_id, name);
create index if not exists testing_students_day_idx on public.testing_students (day_id);
create index if not exists testing_groups_day_idx   on public.testing_groups (day_id);
create index if not exists testing_progress_day_idx on public.testing_progress (day_id);
do $$ declare t text; begin
  foreach t in array array['testing_students', 'testing_groups', 'testing_imports'] loop
    if not exists (select 1 from pg_constraint where conname = t || '_day_fk') then
      execute format('alter table public.%I add constraint %I foreign key (school, day_id) references public.testing_days (school, id) on delete cascade', t, t || '_day_fk');
    end if;
  end loop;
end $$;

-- ---------- fee checkbox + belt correction (Nov 11 2026, additive) ----------
alter table public.testing_progress add column if not exists belt_override text;
alter table public.testing_progress add column if not exists fee_done boolean not null default false;
alter table public.testing_progress add column if not exists fee_by uuid;
alter table public.testing_progress add column if not exists fee_by_name text not null default '';
alter table public.testing_progress add column if not exists fee_at timestamptz;
do $$ begin
  if not exists (select 1 from pg_constraint where conname = 'testing_progress_belt_override_check') then
    alter table public.testing_progress add constraint testing_progress_belt_override_check check (belt_override is null or length(trim(belt_override)) between 1 and 60);
  end if;
end $$;
-- Who checked/unchecked the fee box and when: always written here from the signed-in user, so the app cannot fake it.
create or replace function public.testing_progress_fee() returns trigger language plpgsql security definer set search_path = public as $$
begin
  if (tg_op = 'INSERT' and new.fee_done) or (tg_op = 'UPDATE' and new.fee_done is distinct from old.fee_done) then
    new.fee_by := auth.uid(); new.fee_at := now();
    new.fee_by_name := coalesce((select coalesce(nullif(p.display_name, ''), p.email) from public.profiles p where p.id = auth.uid()), '');
  elsif tg_op = 'INSERT' then
    new.fee_by := null; new.fee_at := null; new.fee_by_name := '';
  else
    new.fee_by := old.fee_by; new.fee_at := old.fee_at; new.fee_by_name := old.fee_by_name;
  end if;
  return new;
end $$;
revoke all on function public.testing_progress_fee() from public, anon, authenticated;
drop trigger if exists testing_progress_fee on public.testing_progress;
create trigger testing_progress_fee before insert or update on public.testing_progress
  for each row execute function public.testing_progress_fee();

-- ---------- Kumdo (older databases: widen the school checks) ----------
-- grade_sparring = Sparring, grade_breaking = Dynamic Cut. Sashes use the belt / belt_override columns. Kumdo has one testing time (slot '').
do $$ declare t text; begin
  foreach t in array array['testing_days', 'testing_students', 'testing_groups', 'testing_progress', 'testing_imports', 'testing_viewers'] loop
    execute format('alter table public.%I drop constraint if exists %I', t, t || '_school_check');
    execute format('alter table public.%I add constraint %I check (school in (''Inverness'', ''Hoover'', ''Kumdo''))', t, t || '_school_check');
  end loop;
end $$;


-- ---------- RLS ----------
alter table public.testing_days     enable row level security;
alter table public.testing_students enable row level security;
alter table public.testing_groups   enable row level security;
alter table public.testing_progress enable row level security;
alter table public.testing_imports  enable row level security;
alter table public.testing_viewers  enable row level security;

revoke all on public.testing_days, public.testing_students, public.testing_groups, public.testing_progress, public.testing_imports, public.testing_viewers from anon, authenticated;
grant select on public.testing_days, public.testing_students, public.testing_imports to authenticated;     -- days/students/imports are written only by the server functions
grant select, insert, update, delete on public.testing_groups, public.testing_progress to authenticated;
grant select on public.testing_viewers to authenticated;

do $$ declare t text; begin
  foreach t in array array['testing_days', 'testing_students', 'testing_groups', 'testing_progress', 'testing_imports', 'testing_viewers'] loop
    execute format('drop policy if exists %I on public.%I', t || '_read', t);
    execute format('drop policy if exists %I on public.%I', t || '_write', t);
  end loop;
end $$;
create policy testing_days_read     on public.testing_days     for select to authenticated using (public.testing_can_read(school));
create policy testing_students_read on public.testing_students for select to authenticated using (public.testing_can_read(school));
create policy testing_groups_read   on public.testing_groups   for select to authenticated using (public.testing_can_read(school));
create policy testing_progress_read on public.testing_progress for select to authenticated using (public.testing_can_read(school));
create policy testing_imports_read  on public.testing_imports  for select to authenticated using (public.testing_can_read(school));
create policy testing_viewers_read  on public.testing_viewers  for select to authenticated using (public.testing_is_owner());
create policy testing_groups_write   on public.testing_groups   for all to authenticated using (public.testing_school_ok(school) and public.testing_day_open(day_id)) with check (public.testing_school_ok(school) and public.testing_day_open(day_id));
create policy testing_progress_write on public.testing_progress for all to authenticated using (public.testing_school_ok(school) and public.testing_day_open(day_id)) with check (public.testing_school_ok(school) and public.testing_day_open(day_id));

-- ---------- CSV import ----------
-- p_school / p_day: the school whose app is importing and its ACTIVE testing day; nothing outside that day is read or written.
-- Dedup is within the testing day only.
-- p_rows: JSON array, one object per CSV row, already trimmed by the app:
--   first, last, email, phone, belt, belt_size, age, fee, enjoy, challenge, goal, parent, slot, slot_raw, completed_on (ISO, no zone)
-- Upsert rules: key = lower(first last)|lower(email). Duplicates inside the file: the latest completed_on wins.
-- Existing student: form fields refresh only if this sign-up is as new as (or newer than) the stored one. Never touches testing_progress.
-- Manual students (added by hand): a CSV row with the same name+email matches them like anyone else; a CSV row with the same NAME
-- matches a manual student who has NO email. Either way the manual record is updated in place (its key becomes the CSV key), grades/notes/groups
-- stay, and its time slot is never overwritten by the file (manual override).
create or replace function public.testing_import(p_school text, p_day uuid, p_rows jsonb, p_file text default '') returns jsonb
  language plpgsql security definer set search_path = public as $$
declare
  v_total int; v_unique int; v_added int := 0; v_updated int := 0; v_unchanged int := 0; v_merged int := 0; v_at timestamptz := now();
  r record; e public.testing_students; v_found boolean; v_merge boolean; v_slot text; v_slot_raw text;
begin
  if not public.testing_school_ok(p_school) then raise exception 'No access to this school' using errcode = '42501'; end if;
  if not exists (select 1 from public.testing_days d where d.id = p_day and d.school = p_school and d.status = 'active') then raise exception 'That testing day is archived (read-only) or does not exist'; end if;
  if jsonb_typeof(p_rows) <> 'array' then raise exception 'rows must be a JSON array'; end if;
  v_total := jsonb_array_length(p_rows);

  create temp table if not exists _ti_rows (like public.testing_students including defaults) on commit drop;
  truncate _ti_rows;
  insert into _ti_rows (school, day_id, student_key, first_name, last_name, email, phone, belt, belt_size, age, fee_method, enjoy, challenge, goal, parent_note, slot, slot_raw, completed_on)
  select distinct on (k)
         p_school, p_day, k, f, l, em, ph, bt, bs, nullif(x->>'age', '')::int, fee, en, ch, go, pa, coalesce(nullif(x->>'slot', ''), ''), coalesce(x->>'slot_raw', ''), nullif(x->>'completed_on', '')::timestamp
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
    select * into e from public.testing_students where school = p_school and day_id = p_day and student_key = r.student_key;
    v_found := found;
    if not v_found and split_part(r.student_key, '|', 2) <> '' then
      -- same name as a manual student who has no email: this is that student's real sign-up
      select * into e from public.testing_students
       where school = p_school and day_id = p_day and manual and email = '' and split_part(student_key, '|', 1) = split_part(r.student_key, '|', 1)
       order by first_imported_at limit 1;
      v_found := found; v_merge := v_found;
    end if;
    if not v_found then
      insert into public.testing_students (school, day_id, student_key, first_name, last_name, email, phone, belt, belt_size, age, fee_method, enjoy, challenge, goal, parent_note, slot, slot_raw, completed_on, first_imported_at, last_imported_at, last_changed_at)
      values (p_school, p_day, r.student_key, r.first_name, r.last_name, r.email, r.phone, r.belt, r.belt_size, r.age, r.fee_method, r.enjoy, r.challenge, r.goal, r.parent_note, r.slot, r.slot_raw, r.completed_on, v_at, v_at, v_at);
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

  insert into public.testing_imports (school, day_id, imported_at, file_name, rows_in_file, unique_in_file, added, updated, unchanged)
  values (p_school, p_day, v_at, left(coalesce(p_file, ''), 200), v_total, v_unique, v_added, v_updated, v_unchanged);
  return jsonb_build_object('rows_in_file', v_total, 'unique_in_file', v_unique, 'duplicates_in_file', v_total - v_unique,
                            'added', v_added, 'updated', v_updated, 'unchanged', v_unchanged, 'merged_manual', v_merged, 'imported_at', v_at);
end $$;
drop function if exists public.testing_import(text, jsonb, text);
revoke all on function public.testing_import(text, uuid, jsonb, text) from public, anon;
grant execute on function public.testing_import(text, uuid, jsonb, text) to authenticated;

-- ---------- manual students (the school's own staff) ----------
-- p_school / p_day: the app's school and its ACTIVE testing day. p: { first, last, belt, age, belt_size, slot, email, phone, fee }. p_id null = add, else edit (manual students only).
create or replace function public.testing_save_student(p_school text, p_day uuid, p_id uuid, p jsonb) returns public.testing_students
  language plpgsql security definer set search_path = public as $$
declare
  f text := regexp_replace(trim(coalesce(p->>'first', '')), '\s+', ' ', 'g'); l text := regexp_replace(trim(coalesce(p->>'last', '')), '\s+', ' ', 'g');
  em text := trim(coalesce(p->>'email', '')); k text; nm text; v_slot text := coalesce(nullif(trim(p->>'slot'), ''), '');
  v_age int := nullif(trim(coalesce(p->>'age', '')), '')::int; out public.testing_students;
begin
  if not public.testing_school_ok(p_school) then raise exception 'No access to this school' using errcode = '42501'; end if;
  if not exists (select 1 from public.testing_days d where d.id = p_day and d.school = p_school and d.status = 'active') then raise exception 'That testing day is archived (read-only) or does not exist'; end if;
  if f = '' or l = '' then raise exception 'First and last name are required'; end if;
  if v_slot not in ('', '4pm', '5pm', '6pm', '7pm', 'makeup') then raise exception 'Unknown testing time'; end if;
  nm := lower(f) || ' ' || lower(l); k := nm || '|' || lower(em);
  -- same student already listed? (same name+email, or same name when either side has no email)
  if exists (select 1 from public.testing_students s
              where s.school = p_school and s.day_id = p_day and (p_id is null or s.id <> p_id) and split_part(s.student_key, '|', 1) = nm
                and (s.student_key = k or s.email = '' or em = '')) then
    raise exception 'That student is already in the list';
  end if;
  if p_id is null then
    insert into public.testing_students (school, day_id, student_key, first_name, last_name, email, phone, belt, belt_size, age, fee_method, slot, slot_raw, manual)
    values (p_school, p_day, k, f, l, em, trim(coalesce(p->>'phone', '')), trim(coalesce(p->>'belt', '')), trim(coalesce(p->>'belt_size', '')), v_age,
            trim(coalesce(p->>'fee', '')), v_slot, 'Added manually', true)
    returning * into out;
  else
    update public.testing_students set student_key = k, first_name = f, last_name = l, email = em, phone = trim(coalesce(p->>'phone', '')),
           belt = trim(coalesce(p->>'belt', '')), belt_size = trim(coalesce(p->>'belt_size', '')), age = v_age, fee_method = trim(coalesce(p->>'fee', '')),
           slot = v_slot, last_changed_at = now()
     where id = p_id and school = p_school and day_id = p_day and manual returning * into out;
    if not found then raise exception 'Only students added by hand can be edited'; end if;
    update public.testing_progress set slot_override = null where student_id = p_id;   -- the form's time replaces any quick time change
  end if;
  return out;
end $$;

create or replace function public.testing_delete_student(p_id uuid) returns void
  language plpgsql security definer set search_path = public as $$
declare v_school text; v_day uuid;
begin
  select school, day_id into v_school, v_day from public.testing_students where id = p_id;
  if v_school is null or not public.testing_school_ok(v_school) then raise exception 'No access to this student' using errcode = '42501'; end if;
  if not public.testing_day_open(v_day) then raise exception 'That testing day is archived (read-only)'; end if;
  delete from public.testing_students where id = p_id and manual;     -- grades/notes/group row go with it (cascade)
  if not found then raise exception 'Only students added by hand can be deleted'; end if;
end $$;
drop function if exists public.testing_save_student(text, uuid, jsonb);

-- ---------- testing days ----------
-- New testing day: empty (nothing carries over). Only one can be active: if one is, p_archive_current must be true (it is archived in the same step).
create or replace function public.testing_new_day(p_school text, p_name text, p_date date default null, p_archive_current boolean default false) returns public.testing_days
  language plpgsql security definer set search_path = public as $$
declare v_name text := regexp_replace(trim(coalesce(p_name, '')), '\s+', ' ', 'g'); out public.testing_days;
begin
  if not public.testing_school_ok(p_school) then raise exception 'No access to this school' using errcode = '42501'; end if;
  if v_name = '' then raise exception 'Give the testing day a name'; end if;
  if length(v_name) > 60 then raise exception 'That name is too long (60 characters at most)'; end if;
  if exists (select 1 from public.testing_days where school = p_school and status = 'active') then
    if not coalesce(p_archive_current, false) then raise exception 'Archive the active testing day first'; end if;
    update public.testing_days set status = 'archived', archived_at = now(), archived_by = auth.uid() where school = p_school and status = 'active';
  end if;
  begin
    insert into public.testing_days (school, name, event_date, status) values (p_school, v_name, p_date, 'active') returning * into out;
  exception when unique_violation then raise exception 'A testing day with that name already exists';
  end;
  return out;
end $$;
-- Archive: the day becomes read-only (RLS and the functions above refuse every change in it).
create or replace function public.testing_archive_day(p_day uuid) returns void
  language plpgsql security definer set search_path = public as $$
declare v_school text;
begin
  select school into v_school from public.testing_days where id = p_day;
  if v_school is null or not public.testing_school_ok(v_school) then raise exception 'No access to this testing day' using errcode = '42501'; end if;
  update public.testing_days set status = 'archived', archived_at = now(), archived_by = auth.uid() where id = p_day and status = 'active';
end $$;

revoke all on function public.testing_save_student(text, uuid, uuid, jsonb), public.testing_delete_student(uuid), public.testing_school_ok(text), public.testing_can_read(text),
  public.testing_new_day(text, text, date, boolean), public.testing_archive_day(uuid), public.testing_is_owner(), public.testing_my_schools(), public.testing_day_open(uuid) from public, anon;
grant execute on function public.testing_save_student(text, uuid, uuid, jsonb), public.testing_delete_student(uuid), public.testing_school_ok(text), public.testing_can_read(text),
  public.testing_new_day(text, text, date, boolean), public.testing_archive_day(uuid), public.testing_is_owner(), public.testing_my_schools(), public.testing_day_open(uuid) to authenticated;

-- ---------- Black Belt Level testing (BBL), Nov 11 2026: see migration_bbl.sql (applied after everything above) ----------
-- Black Belt Level Testing app (Nov 11 2026). ADDITIVE ONLY.
-- One shared app for both schools: school = 'BBL' in the testing_* tables, the student's own school in the new testing_students.home_school
-- (Inverness | Hoover; null for TKD and Kumdo rows). Six testing times: b400 b445 b530 b615 b700 b745 (4:00 ... 7:45 pm).
-- Access: owner = Inverness, Hoover, Kumdo, BBL; head instructor = their assigned TKD school(s) + Kumdo + BBL; everyone else nothing.
-- Grades reuse the four columns: grade_forms = Forms, grade_defense = Striking/Self-defense, grade_sparring = Sparring, grade_breaking = Breaking.
do $$ declare t text; begin
  foreach t in array array['testing_days', 'testing_students', 'testing_groups', 'testing_progress', 'testing_imports', 'testing_viewers'] loop
    execute format('alter table public.%I drop constraint if exists %I', t, t || '_school_check');
    execute format('alter table public.%I add constraint %I check (school in (''Inverness'', ''Hoover'', ''Kumdo'', ''BBL''))', t, t || '_school_check');
  end loop;
end $$;
alter table public.testing_students drop constraint if exists testing_students_slot_check;
alter table public.testing_students add constraint testing_students_slot_check check (slot in ('', '4pm', '5pm', '6pm', '7pm', 'makeup', 'b400', 'b445', 'b530', 'b615', 'b700', 'b745'));
alter table public.testing_groups drop constraint if exists testing_groups_slot_check;
alter table public.testing_groups add constraint testing_groups_slot_check check (slot in ('', '4pm', '5pm', '6pm', '7pm', 'makeup', 'b400', 'b445', 'b530', 'b615', 'b700', 'b745'));
alter table public.testing_progress drop constraint if exists testing_progress_slot_override_check;
alter table public.testing_progress add constraint testing_progress_slot_override_check check (slot_override in ('4pm', '5pm', '6pm', '7pm', 'makeup', 'b400', 'b445', 'b530', 'b615', 'b700', 'b745'));
alter table public.testing_students add column if not exists home_school text;
alter table public.testing_students drop constraint if exists testing_students_home_school_check;
alter table public.testing_students add constraint testing_students_home_school_check check (home_school is null or home_school in ('Inverness', 'Hoover'));

create or replace function public.testing_my_schools() returns text[]
  language sql stable security definer set search_path = public as $$
  select coalesce((select case p.role when 'owner' then array['Inverness', 'Hoover', 'Kumdo', 'BBL']::text[]
                                      when 'head_instructor' then array_remove(array_remove(coalesce(p.schools, '{}'::text[]), 'Kumdo'), 'BBL') || array['Kumdo', 'BBL']::text[]
                                      else '{}'::text[] end
                     from public.profiles p where p.id = auth.uid()), '{}'::text[]);
$$;

CREATE OR REPLACE FUNCTION public.testing_import(p_school text, p_day uuid, p_rows jsonb, p_file text DEFAULT ''::text)
 RETURNS jsonb
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public'
AS $function$
declare
  v_total int; v_unique int; v_added int := 0; v_updated int := 0; v_unchanged int := 0; v_merged int := 0; v_at timestamptz := now();
  r record; e public.testing_students; v_found boolean; v_merge boolean; v_slot text; v_slot_raw text;
begin
  if not public.testing_school_ok(p_school) then raise exception 'No access to this school' using errcode = '42501'; end if;
  if not exists (select 1 from public.testing_days d where d.id = p_day and d.school = p_school and d.status = 'active') then raise exception 'That testing day is archived (read-only) or does not exist'; end if;
  if jsonb_typeof(p_rows) <> 'array' then raise exception 'rows must be a JSON array'; end if;
  v_total := jsonb_array_length(p_rows);

  create temp table if not exists _ti_rows (like public.testing_students including defaults) on commit drop;
  truncate _ti_rows;
  insert into _ti_rows (school, day_id, student_key, first_name, last_name, email, phone, belt, belt_size, age, fee_method, enjoy, challenge, goal, parent_note, slot, slot_raw, completed_on, home_school)
  select distinct on (k)
         p_school, p_day, k, f, l, em, ph, bt, bs, nullif(x->>'age', '')::int, fee, en, ch, go, pa, coalesce(nullif(x->>'slot', ''), ''), coalesce(x->>'slot_raw', ''), nullif(x->>'completed_on', '')::timestamp,
         case when p_school = 'BBL' and trim(coalesce(x->>'home_school', '')) in ('Inverness', 'Hoover') then trim(x->>'home_school') end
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
  -- Black Belt Level testing is shared by both schools: every row must say which school the student is from
  if p_school = 'BBL' and exists (select 1 from _ti_rows where home_school is null) then raise exception 'Choose the school (Inverness or Hoover) for this file'; end if;

  for r in select * from _ti_rows loop
    v_merge := false;
    select * into e from public.testing_students where school = p_school and day_id = p_day and student_key = r.student_key;
    v_found := found;
    if not v_found and split_part(r.student_key, '|', 2) <> '' then
      -- same name as a manual student who has no email: this is that student's real sign-up
      select * into e from public.testing_students
       where school = p_school and day_id = p_day and manual and email = '' and split_part(student_key, '|', 1) = split_part(r.student_key, '|', 1)
       order by first_imported_at limit 1;
      v_found := found; v_merge := v_found;
    end if;
    if not v_found then
      insert into public.testing_students (school, day_id, student_key, first_name, last_name, email, phone, belt, belt_size, age, fee_method, enjoy, challenge, goal, parent_note, slot, slot_raw, completed_on, first_imported_at, last_imported_at, last_changed_at, home_school)
      values (p_school, p_day, r.student_key, r.first_name, r.last_name, r.email, r.phone, r.belt, r.belt_size, r.age, r.fee_method, r.enjoy, r.challenge, r.goal, r.parent_note, r.slot, r.slot_raw, r.completed_on, v_at, v_at, v_at, r.home_school);
      v_added := v_added + 1;
    else
      v_slot := case when e.manual then e.slot else r.slot end;           -- a manual time is never overwritten by the file
      v_slot_raw := case when e.manual then e.slot_raw else r.slot_raw end;
      if v_merge or (
           (e.completed_on is null or r.completed_on is null or r.completed_on >= e.completed_on)
           and (e.first_name, e.last_name, e.email, e.phone, e.belt, e.belt_size, e.age, e.fee_method, e.enjoy, e.challenge, e.goal, e.parent_note, e.slot, e.slot_raw, e.completed_on, e.home_school)
               is distinct from
               (r.first_name, r.last_name, r.email, r.phone, r.belt, r.belt_size, r.age, r.fee_method, r.enjoy, r.challenge, r.goal, r.parent_note, v_slot, v_slot_raw, r.completed_on, coalesce(r.home_school, e.home_school))) then
        update public.testing_students set student_key = r.student_key, first_name = r.first_name, last_name = r.last_name, email = r.email, phone = r.phone, belt = r.belt,
          belt_size = r.belt_size, age = r.age, fee_method = r.fee_method, enjoy = r.enjoy, challenge = r.challenge, goal = r.goal,
          parent_note = r.parent_note, slot = v_slot, slot_raw = v_slot_raw, completed_on = r.completed_on, home_school = coalesce(r.home_school, e.home_school), last_imported_at = v_at, last_changed_at = v_at
        where id = e.id;
        v_updated := v_updated + 1; if v_merge then v_merged := v_merged + 1; end if;
      else
        update public.testing_students set last_imported_at = v_at where id = e.id;
        v_unchanged := v_unchanged + 1;
      end if;
    end if;
  end loop;

  insert into public.testing_imports (school, day_id, imported_at, file_name, rows_in_file, unique_in_file, added, updated, unchanged)
  values (p_school, p_day, v_at, left(coalesce(p_file, ''), 200), v_total, v_unique, v_added, v_updated, v_unchanged);
  return jsonb_build_object('rows_in_file', v_total, 'unique_in_file', v_unique, 'duplicates_in_file', v_total - v_unique,
                            'added', v_added, 'updated', v_updated, 'unchanged', v_unchanged, 'merged_manual', v_merged, 'imported_at', v_at);
end $function$;

CREATE OR REPLACE FUNCTION public.testing_save_student(p_school text, p_day uuid, p_id uuid, p jsonb)
 RETURNS testing_students
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public'
AS $function$
declare
  f text := regexp_replace(trim(coalesce(p->>'first', '')), '\s+', ' ', 'g'); l text := regexp_replace(trim(coalesce(p->>'last', '')), '\s+', ' ', 'g');
  em text := trim(coalesce(p->>'email', '')); k text; nm text; v_slot text := coalesce(nullif(trim(p->>'slot'), ''), '');
  v_age int := nullif(trim(coalesce(p->>'age', '')), '')::int; out public.testing_students;
  v_home text := case when p_school = 'BBL' then nullif(trim(coalesce(p->>'home_school', '')), '') end;
begin
  if not public.testing_school_ok(p_school) then raise exception 'No access to this school' using errcode = '42501'; end if;
  if not exists (select 1 from public.testing_days d where d.id = p_day and d.school = p_school and d.status = 'active') then raise exception 'That testing day is archived (read-only) or does not exist'; end if;
  if f = '' or l = '' then raise exception 'First and last name are required'; end if;
  if v_slot not in ('', '4pm', '5pm', '6pm', '7pm', 'makeup', 'b400', 'b445', 'b530', 'b615', 'b700', 'b745') then raise exception 'Unknown testing time'; end if;
  if p_school = 'BBL' and (v_home is null or v_home not in ('Inverness', 'Hoover')) then raise exception 'Choose the school (Inverness or Hoover)'; end if;
  nm := lower(f) || ' ' || lower(l); k := nm || '|' || lower(em);
  -- same student already listed? (same name+email, or same name when either side has no email)
  if exists (select 1 from public.testing_students s
              where s.school = p_school and s.day_id = p_day and (p_id is null or s.id <> p_id) and split_part(s.student_key, '|', 1) = nm
                and (s.student_key = k or s.email = '' or em = '')) then
    raise exception 'That student is already in the list';
  end if;
  if p_id is null then
    insert into public.testing_students (school, day_id, student_key, first_name, last_name, email, phone, belt, belt_size, age, fee_method, slot, slot_raw, manual, home_school)
    values (p_school, p_day, k, f, l, em, trim(coalesce(p->>'phone', '')), trim(coalesce(p->>'belt', '')), trim(coalesce(p->>'belt_size', '')), v_age,
            trim(coalesce(p->>'fee', '')), v_slot, 'Added manually', true, v_home)
    returning * into out;
  else
    update public.testing_students set student_key = k, first_name = f, last_name = l, email = em, phone = trim(coalesce(p->>'phone', '')),
           belt = trim(coalesce(p->>'belt', '')), belt_size = trim(coalesce(p->>'belt_size', '')), age = v_age, fee_method = trim(coalesce(p->>'fee', '')),
           slot = v_slot, home_school = v_home, last_changed_at = now()
     where id = p_id and school = p_school and day_id = p_day and manual returning * into out;
    if not found then raise exception 'Only students added by hand can be edited'; end if;
    update public.testing_progress set slot_override = null where student_id = p_id;   -- the form's time replaces any quick time change
  end if;
  return out;
end $function$;

-- ---------- "Showed" checkbox under each student's name (Nov 12 2026, additive) ----------
-- Lives on testing_progress like the fee box, so the same RLS applies (owner + that school's heads, active day only)
-- and CSV import (testing_import) never touches it: re-imports can't overwrite or clear it. Archiving a day keeps it.
alter table public.testing_progress add column if not exists showed boolean not null default false;
comment on column public.testing_progress.showed is 'Student showed up for testing (checkbox under the name). Never written by imports.';
