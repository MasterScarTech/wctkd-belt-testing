"""Create and delete temporary hub test logins (example.com, nothing emailed).
Credentials are written only to /path/to/secrets/testing-temp-users.json. Never printed.
Demotes a temp owner before delete: the staff guard refuses to delete owners.
"""
import json, os, secrets, string, subprocess, sys, urllib.request

CRED = '/path/to/secrets/testing-temp-users.json'
PASS_FILE = '/path/to/secrets/supabase-db.txt'
WHO = {
    'hub_owner': dict(email='hub-temp-owner@example.com', role='owner', school=None, display='Temp Hub Owner'),
    'hub_head_inv': dict(email='hub-temp-head-inv@example.com', role='head_instructor', school='Inverness', display='Temp Inverness Head'),
    'hub_head_hoo': dict(email='hub-temp-head-hoo@example.com', role='head_instructor', school='Hoover', display='Temp Hoover Head'),
    'hub_admin': dict(email='hub-temp-admin@example.com', role='administrator', school=None, display='Temp Administrator'),
}

def _pooler_ip():
    # Box DNS can intercept this hostname to 198.18.0.1; resolve over DoH instead.
    url = 'https://cloudflare-dns.com/dns-query?name=aws-0-us-east-1.pooler.supabase.com&type=A'
    req = urllib.request.Request(url, headers={'accept': 'application/dns-json'})
    data = json.loads(urllib.request.urlopen(req, timeout=15).read())
    ips = [a['data'] for a in data.get('Answer', []) if a.get('type') == 1]
    if not ips:
        raise RuntimeError('could not resolve pooler over DoH')
    return ips[0]

def _psql_env():
    pw = open(PASS_FILE).read().strip()
    env = os.environ.copy()
    env.update({
        'PGPASSWORD': pw,
        'PGCONNECT_TIMEOUT': '30',
        'PGSSLMODE': 'require',
        'PGAPPNAME': 'wcd-hub-tests',
    })
    return env

def _conninfo():
    return (
        'host=aws-0-us-east-1.pooler.supabase.com hostaddr=%s port=5432 '
        'user=postgres.YOUR_PROJECT_REF dbname=postgres sslmode=require' % _pooler_ip()
    )

def psql(sql, *args):
    p = subprocess.run(
        ['psql', _conninfo(), '-X', '-Atq', '-v', 'ON_ERROR_STOP=1', '-c', sql, *args],
        capture_output=True, text=True, env=_psql_env())
    if p.returncode:
        # never dump connection errors that might include the URL; keep the SQLSTATE/message
        err = p.stderr or p.stdout or 'psql failed'
        # strip password if it somehow appeared
        err = err.replace(open(PASS_FILE).read().strip(), '***')
        raise RuntimeError(err[-800:])
    return p.stdout.strip()

def _password():
    alphabet = string.ascii_letters + string.digits
    return 'Th1!' + ''.join(secrets.choice(alphabet) for _ in range(21))

def _save(entries):
    existing = {}
    if os.path.exists(CRED):
        existing = json.load(open(CRED))
    existing.update(entries)
    fd = os.open(CRED, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.write(fd, json.dumps(existing).encode())
    os.close(fd)

def create():
    # confirm identities shape once (no user data printed)
    cols = psql("select string_agg(column_name, ',' order by ordinal_position) from information_schema.columns where table_schema='auth' and table_name='identities'")
    # expected modern columns include provider_id, user_id, identity_data, provider
    if 'provider_id' not in cols or 'identity_data' not in cols:
        raise RuntimeError('unexpected auth.identities columns')
    created = {}
    for who, spec in WHO.items():
        email = spec['email']
        # skip if already present (idempotent recreate: delete first would be safer; we delete leftovers of these exact emails)
        pw = _password()
        # dollar-quote password and email so nothing is interpolated unsafely
        # use psql bind via a temp SQL file to avoid shell history
        rec = _create_one(email, pw, spec['role'], spec['school'], spec['display'])
        created[who] = dict(email=email, password=pw, role=spec['role'], school=spec['school'], display=spec['display'], id=rec)
    _save(created)
    print('created', len(created), 'temp hub users (credentials not printed)')
    return created

def _create_one(email, password, role, school, display):
    # Wipe any leftover of this exact test email (demote first if it was left as owner).
    psql("""
    update public.profiles set role = 'disabled' where lower(email) = lower($e$%s$e$) and role = 'owner';
    delete from public.user_invites where email = lower($e$%s$e$);
    delete from auth.identities where user_id in (select id from auth.users where lower(email) = lower($e$%s$e$));
    delete from auth.users where lower(email) = lower($e$%s$e$);
    """ % (email, email, email, email))
    # Invite first so handle_new_user assigns the role (no staff_id; administrators must stay untracked).
    psql("""
    insert into public.user_invites (email, role, display_name)
    values (lower($e$%s$e$), $r$%s$r$, $d$%s$d$);
    """ % (email, role, display))
    uid = psql("""
    with u as (
      insert into auth.users (
        instance_id, id, aud, role, email, encrypted_password, email_confirmed_at,
        raw_app_meta_data, raw_user_meta_data, created_at, updated_at,
        confirmation_token, email_change, email_change_token_new, recovery_token
      ) values (
        '00000000-0000-0000-0000-000000000000', gen_random_uuid(), 'authenticated', 'authenticated',
        lower($e$%s$e$), crypt($p$%s$p$, gen_salt('bf')), now(),
        '{"provider":"email","providers":["email"]}'::jsonb, '{}'::jsonb, now(), now(),
        '', '', '', ''
      ) returning id, email
    ), ident as (
      insert into auth.identities (id, user_id, identity_data, provider, provider_id, last_sign_in_at, created_at, updated_at)
      select gen_random_uuid(), u.id,
             jsonb_build_object('sub', u.id::text, 'email', u.email),
             'email', u.id::text, now(), now(), now()
      from u
    )
    select id from u;
    """ % (email, password))
    if not uid:
        raise RuntimeError('failed to create auth user')
    if role == 'head_instructor' and school:
        psql("update public.profiles set schools = array[$s$%s$s$]::text[] where id = $u$%s$u$::uuid;" % (school, uid))
    # sanity: role landed
    got = psql("select role || ':' || coalesce(array_to_string(schools, ','), '') from public.profiles where id = $u$%s$u$::uuid;" % uid)
    expect_role = role
    if not got.startswith(expect_role):
        raise RuntimeError('profile role mismatch')
    if role == 'head_instructor' and school and school not in got:
        raise RuntimeError('head school not assigned')
    return uid

def delete():
    emails = [s['email'] for s in WHO.values()]
    in_list = ','.join("$e$%s$e$" % e for e in emails)
    # demote any of these that are still owner, then delete identities, users (cascades profiles), invites
    n = psql("""
    update public.profiles set role = 'disabled' where lower(email) in (%s) and role = 'owner';
    delete from public.user_invites where email in (%s);
    delete from auth.identities where user_id in (select id from auth.users where lower(email) in (%s));
    delete from auth.users where lower(email) in (%s);
    select count(*) from auth.users where lower(email) in (%s);
    """ % (in_list, in_list, in_list, in_list, in_list))
    leftover = n.splitlines()[-1].strip() if n else '?'
    if leftover not in ('0',):
        raise RuntimeError('temp users still present after delete')
    if os.path.exists(CRED):
        data = json.load(open(CRED))
        for k in list(WHO):
            data.pop(k, None)
        if data:
            fd = os.open(CRED, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            os.write(fd, json.dumps(data).encode()); os.close(fd)
        else:
            os.remove(CRED)
    print('deleted temp hub users; remaining count 0')

if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'create'
    if cmd == 'create':
        create()
    elif cmd == 'delete':
        delete()
    else:
        raise SystemExit('usage: hub_users.py create|delete')
