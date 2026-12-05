-- Kumdo testing app (Nov 11 2026). ADDITIVE: the testing_* tables also accept school = 'Kumdo'.
-- Access: owner = Inverness, Hoover, Kumdo; head instructor = their assigned TKD school(s) (unchanged) PLUS Kumdo
-- (the owner: "me and the head instructors", any head, not school-matched). Every other role: nothing (unchanged).
-- Kumdo reuses the four grade columns: grade_forms = Form, grade_defense = Gyukkum/Partner Defenses,
-- grade_sparring = Sparring, grade_breaking = Dynamic Cut. Sashes use the belt / belt_override columns. Kumdo has one testing time (slot '').
do $$ declare t text; begin
  foreach t in array array['testing_days', 'testing_students', 'testing_groups', 'testing_progress', 'testing_imports', 'testing_viewers'] loop
    execute format('alter table public.%I drop constraint if exists %I', t, t || '_school_check');
    execute format('alter table public.%I add constraint %I check (school in (''Inverness'', ''Hoover'', ''Kumdo''))', t, t || '_school_check');
  end loop;
end $$;

create or replace function public.testing_my_schools() returns text[]
  language sql stable security definer set search_path = public as $$
  select coalesce((select case p.role when 'owner' then array['Inverness', 'Hoover', 'Kumdo']::text[]
                                      when 'head_instructor' then array_remove(coalesce(p.schools, '{}'::text[]), 'Kumdo') || array['Kumdo']::text[]
                                      else '{}'::text[] end
                     from public.profiles p where p.id = auth.uid()), '{}'::text[]);
$$;
