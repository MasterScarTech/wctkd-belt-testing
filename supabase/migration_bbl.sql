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
