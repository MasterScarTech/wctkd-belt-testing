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
