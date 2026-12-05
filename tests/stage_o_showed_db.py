#!/usr/bin/env python3
"""Stage O (database): the "Showed" box on testing_progress, against the REAL staff Supabase database, for all four apps.
Everything runs inside ONE transaction that is ROLLED BACK at the end, so nothing is left behind (no temp users, no temp students,
the real testing day is never actually archived). Requests run as the signed-in owner through the same RLS PostgREST uses
(role authenticated + request.jwt.claims), never as service-role.
Checks per app: temp student via the real testing_import(); Showed defaults to unchecked; check / uncheck persist; re-import of a newer
row (even one carrying a forged "showed": false) never overwrites or clears it; a brand-new imported student starts unchecked;
anonymous cannot write it; archiving the day keeps the value and makes it read-only."""
import json, sys; sys.path.insert(0, __file__.rsplit('/', 1)[0])
from hub_users import psql
OWNER = psql("select p.id from public.profiles p where p.role = 'owner' order by p.created_at limit 1")
assert OWNER and len(OWNER) == 36
AS_OWNER = f"set local role authenticated; select set_config('request.jwt.claims', '{json.dumps({'sub': OWNER, 'role': 'authenticated'})}', true);"
AS_ANON = "set local role anon; select set_config('request.jwt.claims', '{\"role\":\"anon\"}', true);"
AS_PG = "reset role;"
def row(school, first, completed, extra=None):
    r = {'first': first, 'last': 'Testonly', 'email': first.lower().replace(' ', '-') + '@example.invalid', 'belt': 'Yellow', 'age': 9,
         'slot': '' if school == 'Kumdo' else ('b400' if school == 'BBL' else '4pm'), 'completed_on': completed}
    if school == 'BBL': r['home_school'] = 'Hoover'
    r.update(extra or {}); return json.dumps([r]).replace("'", "''")
out = []
for school in ['Inverness', 'Hoover', 'Kumdo', 'BBL']:
    day = psql(f"select id from public.testing_days where school = '{school}' and status = 'active'")
    n_before = psql(f"select count(*) from public.testing_students where day_id = '{day}'")
    sid = f"(select id from public.testing_students where day_id = '{day}' and student_key = 'zz showed testonly|zz-showed@example.invalid')"
    shw = f"(select showed from public.testing_progress where student_id = {sid})"
    sql = f"""
begin;
{AS_OWNER}
select 'import_new_added|' || (public.testing_import('{school}', '{day}', '{row(school, 'Zz Showed', '2026-11-01T10:00:00')}', 'zz-test.csv')->>'added' = '1');
insert into public.testing_progress (student_id) values ({sid}) on conflict (student_id) do nothing;
select 'default_unchecked|' || ({shw} = false);
insert into public.testing_progress (student_id, showed) values ({sid}, true) on conflict (student_id) do update set showed = excluded.showed;
select 'check_saved|' || ({shw} = true);
select 'reimport_updated|' || (public.testing_import('{school}', '{day}', '{row(school, 'Zz Showed', '2026-11-05T10:00:00', {'age': 10})}', 'zz-test2.csv')->>'updated' = '1');
select 'reimport_keeps_showed|' || ({shw} = true);
select 'reimport_refreshed_age|' || ((select age from public.testing_students where id = {sid}) = 10);
select 'forged_showed_false_ignored|' || (public.testing_import('{school}', '{day}', '{row(school, 'Zz Showed', '2026-11-06T10:00:00', {'age': 11, 'showed': False})}', 'zz-test3.csv') is not null and {shw} = true);
select 'new_student_unchecked|' || (public.testing_import('{school}', '{day}', '{row(school, 'Zz Showed Two', '2026-11-06T10:00:00')}', 'zz-test4.csv')->>'added' = '1'
   and coalesce((select p.showed from public.testing_progress p join public.testing_students s on s.id = p.student_id where s.day_id = '{day}' and s.first_name = 'Zz Showed Two'), false) = false);
update public.testing_progress set showed = false where student_id = {sid};
select 'uncheck_saved|' || ({shw} = false);
update public.testing_progress set showed = true where student_id = {sid};
select 'recheck_saved|' || ({shw} = true);
{AS_ANON}
do $do$ begin
  begin perform 1 from public.testing_progress limit 1; perform set_config('t.anon_read', 'allowed', true);
  exception when insufficient_privilege then perform set_config('t.anon_read', 'denied', true); end;
  begin update public.testing_progress set showed = false where school = '{school}'; perform set_config('t.anon_write', 'allowed', true);
  exception when insufficient_privilege then perform set_config('t.anon_write', 'denied', true); end;
end $do$;
{AS_PG}
select 'anon_cannot_read|' || (current_setting('t.anon_read') = 'denied');
select 'anon_cannot_clear|' || (current_setting('t.anon_write') = 'denied' and {shw} = true);
{AS_OWNER}
select public.testing_archive_day('{day}');
select 'archive_keeps_showed|' || ({shw} = true);
update public.testing_progress set showed = false where student_id = {sid};
select 'archived_day_read_only|' || ({shw} = true);
{AS_PG}
select 'no_real_progress_changed|' || (count(*) = 0) from public.testing_progress p join public.testing_students s on s.id = p.student_id
  where s.day_id = '{day}' and s.last_name <> 'Testonly' and p.updated_at > now() - interval '1 minute' and p.updated_at >= transaction_timestamp();
rollback;
"""
    res = psql(sql)
    for line in res.splitlines():
        if '|' in line and line.split('|')[1] in ('true', 'false'):
            k, v = line.split('|', 1); ok = v == 'true'; out.append(ok); print(('  PASS ' if ok else '  FAIL ') + f'{school}: {k}', flush=True)
    n_after = psql(f"select count(*) from public.testing_students where day_id = '{day}'")
    st = psql(f"select status from public.testing_days where id = '{day}'")
    left = psql(f"select count(*) from public.testing_students where last_name = 'Testonly' and first_name like 'Zz Showed%'")
    ok = n_before == n_after and st == 'active' and left == '0'; out.append(ok)
    print(('  PASS ' if ok else '  FAIL ') + f'{school}: rolled back (students {n_before} -> {n_after}, day still {st}, temp rows left {left})', flush=True)
print(f'\n{sum(out)}/{len(out)} checks passed'); raise SystemExit(0 if all(out) else 1)
