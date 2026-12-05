alter table public.testing_students add column if not exists manual boolean not null default false;

-- ---------- CSV import ----------
-- p_rows: JSON array, one object per CSV row, already trimmed by the app:
--   first, last, email, phone, belt, belt_size, age, fee, enjoy, challenge, goal, parent, slot, slot_raw, completed_on (ISO, no zone)
-- Upsert rules: key = lower(first last)|lower(email). Duplicates inside the file: the latest completed_on wins.
-- Existing student: form fields refresh only if this sign-up is as new as (or newer than) the stored one. Never touches testing_progress.
-- Manual students (added by hand): a CSV row with the same name+email matches them like anyone else; a CSV row with the same NAME
-- matches a manual student who has NO email. Either way the manual record is updated in place (its key becomes the CSV key), grades/notes/groups
-- stay, and its time slot is never overwritten by the file (manual override).
create or replace function public.testing_import(p_rows jsonb, p_file text default '') returns jsonb
  language plpgsql security definer set search_path = public as $$
declare
  v_total int; v_unique int; v_added int := 0; v_updated int := 0; v_unchanged int := 0; v_merged int := 0; v_at timestamptz := now();
  r record; e public.testing_students; v_found boolean; v_merge boolean; v_slot text; v_slot_raw text;
begin
  if not public.wct_is_owner() then raise exception 'Only the owner can import' using errcode = '42501'; end if;
  if jsonb_typeof(p_rows) <> 'array' then raise exception 'rows must be a JSON array'; end if;
  v_total := jsonb_array_length(p_rows);

  create temp table if not exists _ti_rows (like public.testing_students including defaults) on commit drop;
  truncate _ti_rows;
  insert into _ti_rows (student_key, first_name, last_name, email, phone, belt, belt_size, age, fee_method, enjoy, challenge, goal, parent_note, slot, slot_raw, completed_on)
  select distinct on (k)
         k, f, l, em, ph, bt, bs, nullif(x->>'age', '')::int, fee, en, ch, go, pa, coalesce(nullif(x->>'slot', ''), ''), coalesce(x->>'slot_raw', ''), nullif(x->>'completed_on', '')::timestamp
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
    select * into e from public.testing_students where student_key = r.student_key;
    v_found := found;
    if not v_found and split_part(r.student_key, '|', 2) <> '' then
      -- same name as a manual student who has no email: this is that student's real sign-up
      select * into e from public.testing_students
       where manual and email = '' and split_part(student_key, '|', 1) = split_part(r.student_key, '|', 1)
       order by first_imported_at limit 1;
      v_found := found; v_merge := v_found;
    end if;
    if not v_found then
      insert into public.testing_students (student_key, first_name, last_name, email, phone, belt, belt_size, age, fee_method, enjoy, challenge, goal, parent_note, slot, slot_raw, completed_on, first_imported_at, last_imported_at, last_changed_at)
      values (r.student_key, r.first_name, r.last_name, r.email, r.phone, r.belt, r.belt_size, r.age, r.fee_method, r.enjoy, r.challenge, r.goal, r.parent_note, r.slot, r.slot_raw, r.completed_on, v_at, v_at, v_at);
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

  insert into public.testing_imports (imported_at, file_name, rows_in_file, unique_in_file, added, updated, unchanged)
  values (v_at, left(coalesce(p_file, ''), 200), v_total, v_unique, v_added, v_updated, v_unchanged);
  return jsonb_build_object('rows_in_file', v_total, 'unique_in_file', v_unique, 'duplicates_in_file', v_total - v_unique,
                            'added', v_added, 'updated', v_updated, 'unchanged', v_unchanged, 'merged_manual', v_merged, 'imported_at', v_at);
end $$;
revoke all on function public.testing_import(jsonb, text) from public, anon;
grant execute on function public.testing_import(jsonb, text) to authenticated;
revoke all on function public.testing_can_read() from public, anon;
grant execute on function public.testing_can_read() to authenticated;

-- ---------- manual students (owner only) ----------
-- p: { first, last, belt, age, belt_size, slot, email, phone, fee }. p_id null = add, else edit (manual students only).
create or replace function public.testing_save_student(p_id uuid, p jsonb) returns public.testing_students
  language plpgsql security definer set search_path = public as $$
declare
  f text := regexp_replace(trim(coalesce(p->>'first', '')), '\s+', ' ', 'g'); l text := regexp_replace(trim(coalesce(p->>'last', '')), '\s+', ' ', 'g');
  em text := trim(coalesce(p->>'email', '')); k text; nm text; v_slot text := coalesce(nullif(trim(p->>'slot'), ''), '');
  v_age int := nullif(trim(coalesce(p->>'age', '')), '')::int; out public.testing_students;
begin
  if not public.wct_is_owner() then raise exception 'Only the owner can add students' using errcode = '42501'; end if;
  if f = '' or l = '' then raise exception 'First and last name are required'; end if;
  if v_slot not in ('', '4pm', '5pm', '6pm', '7pm', 'makeup') then raise exception 'Unknown testing time'; end if;
  nm := lower(f) || ' ' || lower(l); k := nm || '|' || lower(em);
  -- same student already listed? (same name+email, or same name when either side has no email)
  if exists (select 1 from public.testing_students s
              where (p_id is null or s.id <> p_id) and split_part(s.student_key, '|', 1) = nm
                and (s.student_key = k or s.email = '' or em = '')) then
    raise exception 'That student is already in the list';
  end if;
  if p_id is null then
    insert into public.testing_students (student_key, first_name, last_name, email, phone, belt, belt_size, age, fee_method, slot, slot_raw, manual)
    values (k, f, l, em, trim(coalesce(p->>'phone', '')), trim(coalesce(p->>'belt', '')), trim(coalesce(p->>'belt_size', '')), v_age,
            trim(coalesce(p->>'fee', '')), v_slot, 'Added manually', true)
    returning * into out;
  else
    update public.testing_students set student_key = k, first_name = f, last_name = l, email = em, phone = trim(coalesce(p->>'phone', '')),
           belt = trim(coalesce(p->>'belt', '')), belt_size = trim(coalesce(p->>'belt_size', '')), age = v_age, fee_method = trim(coalesce(p->>'fee', '')),
           slot = v_slot, last_changed_at = now()
     where id = p_id and manual returning * into out;
    if not found then raise exception 'Only students added by hand can be edited'; end if;
  end if;
  return out;
end $$;

create or replace function public.testing_delete_student(p_id uuid) returns void
  language plpgsql security definer set search_path = public as $$
begin
  if not public.wct_is_owner() then raise exception 'Only the owner can delete students' using errcode = '42501'; end if;
  delete from public.testing_students where id = p_id and manual;     -- grades/notes/group row go with it (cascade)
  if not found then raise exception 'Only students added by hand can be deleted'; end if;
end $$;
revoke all on function public.testing_save_student(uuid, jsonb), public.testing_delete_student(uuid) from public, anon;
grant execute on function public.testing_save_student(uuid, jsonb), public.testing_delete_student(uuid) to authenticated;
