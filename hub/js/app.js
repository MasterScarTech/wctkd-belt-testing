/*
 * World Class Dojang hub: staff-site login (email + password + Turnstile, no 2-step),
 * then a one-screen picker of the apps this person can actually use (testing apps by school, plus Lead Funnel).
 * Access is decided by testing_my_schools() in the database (owner = all four testing apps;
 * head instructor = their assigned TKD school(s) + Kumdo + BBL; everyone else = none).
 */
(function () {
  const C = window.HUB_CONFIG;
  const sb = window.supabase.createClient(C.SUPABASE_URL, C.SUPABASE_ANON_KEY);
  const root = document.getElementById('app');
  const ACTIVE_KEY = 'wctkd-hub-last-active';
  let widgetId = null;

  const APPS = [
    { school: 'Inverness', title: 'Inverness Testing', blurb: 'Belt testing for the Inverness school.', href: 'https://inverness-testing.example.com' },
    { school: 'Hoover', title: 'Hoover Testing', blurb: 'Belt testing for the Hoover school.', href: 'https://hoover-testing.example.com' },
    { school: 'Kumdo', title: 'Kumdo Testing', blurb: 'Kumdo testing for World Class Dojang.', href: 'https://kumdo-testing.example.com' },
    { school: 'BBL', title: 'Black Belt Level Testing', blurb: 'Black Belt Level testing for Inverness and Hoover.', href: 'https://bbl-testing.example.com' },
  ];
  // Lead Funnel: shown to everyone who reaches the picker (owner + head instructors). The app itself school-scopes access.
  const LEADS = { title: 'Lead Funnel', blurb: 'Track new families from inquiry to signed, by school.', href: 'https://leads.example.com' };
  const BBPREP = { title: 'Black Belt Prep', blurb: 'Move black belt candidates from their entry rank to testing, by school and Dan.', href: 'https://bbprep.example.com' };
  const STAFF = { title: 'World Class Staff', blurb: 'Opens the staff site. It has its own sign-in, including 2-step.', href: 'https://staff.example.com' };
  // WCTKD student app: public download page (iOS + Android) and the app's admin site. Both off-site.
  const STUDENT_APP = { title: 'Student App Download', blurb: 'The page to share with families: App Store and Google Play links plus QR codes.', href: 'https://student.example.com' };
  const APP_ADMIN = { title: 'WCTKD App Admin', blurb: 'Manage the student app. Opens the admin site, which has its own sign-in.', href: 'https://admin-example.netlify.app' };

  function h(sel, attrs, ...kids) {
    const m = sel.match(/^([a-z0-9]*)((?:[.#][\w-]+)*)$/i);
    const el = document.createElement(m[1] || 'div');
    (m[2].match(/[.#][\w-]+/g) || []).forEach((t) => { if (t[0] === '.') el.classList.add(t.slice(1)); else el.id = t.slice(1); });
    if (attrs && (typeof attrs !== 'object' || attrs.nodeType || Array.isArray(attrs))) { kids.unshift(attrs); attrs = null; }
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v == null || v === false) continue;
      if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
      else if (k === 'class') v.split(' ').filter(Boolean).forEach((c) => el.classList.add(c));
      else if (k === 'value') el.value = v;
      else if (k === 'checked' || k === 'disabled' || k === 'selected') { if (v) el[k] = true; }
      else el.setAttribute(k, v === true ? '' : v);
    }
    const add = (k) => { if (k == null || k === false) return; if (Array.isArray(k)) k.forEach(add); else el.append(k.nodeType ? k : document.createTextNode(String(k))); };
    kids.forEach(add);
    return el;
  }

  const touch = (() => { let t = 0; return () => { const n = Date.now(); if (n - t > 30000) { t = n; try { localStorage.setItem(ACTIVE_KEY, String(n)); } catch (e) {} } }; })();
  ['pointerdown', 'keydown', 'touchstart', 'scroll'].forEach((ev) => window.addEventListener(ev, touch, { passive: true }));
  function idleExpired() {
    const last = parseInt(localStorage.getItem(ACTIVE_KEY) || '0', 10);
    return last && Date.now() - last > C.IDLE_SIGNOUT_HOURS * 3600 * 1000;
  }

  async function signOut() {
    try { localStorage.removeItem(ACTIVE_KEY); } catch (e) {}
    await sb.auth.signOut();
    location.reload();
  }

  function shell(...kids) {
    return h('main.auth', h('img.auth-logo', { src: 'assets/logo.png', alt: 'World Class Tae Kwon Do' }),
      h('h1', 'World Class Dojang'), h('p.muted', 'World Class Tae Kwon Do'), ...kids);
  }

  function showLogin(onDone, msg) {
    const err = h('p.error', { role: 'alert', id: 'login-error' }, msg || '');
    const email = h('input#login-email', { type: 'email', autocomplete: 'username', required: true, placeholder: 'Email', inputmode: 'email' });
    const pw = h('input#login-password', { type: 'password', autocomplete: 'current-password', required: true, placeholder: 'Password' });
    const cap = h('div#login-captcha');
    const btn = h('button#login-submit.btn.primary.big', { type: 'submit' }, 'Sign in');
    const form = h('form', {
      onsubmit: async (e) => {
        e.preventDefault(); err.textContent = ''; btn.disabled = true;
        const token = window.turnstile && widgetId != null ? window.turnstile.getResponse(widgetId) : '';
        const { error } = await sb.auth.signInWithPassword({ email: email.value.trim(), password: pw.value, options: { captchaToken: token || undefined } });
        if (error) {
          err.textContent = /captcha/i.test(error.message) ? 'Please finish the "I am human" check, then try again.' : 'That email or password is not right.';
          if (window.turnstile && widgetId != null) window.turnstile.reset(widgetId);
          btn.disabled = false; return;
        }
        touch(); onDone();
      },
    }, email, pw, cap, err, btn,
    h('p.muted.small', 'Use your World Class Staff login (same email and password). Forgot it? Reset it on the staff site.'));
    root.replaceChildren(shell(form));
    const render = () => {
      if (!window.turnstile) return setTimeout(render, 250);
      widgetId = window.turnstile.render(cap, { sitekey: C.TURNSTILE_SITE_KEY, theme: 'light' });
    };
    if (C.TURNSTILE_SITE_KEY) render();
    email.focus();
  }

  function showDenied() {
    root.replaceChildren(shell(
      h('p.error#hub-denied', 'This login does not have access to World Class Dojang. Only the owner and head instructors can open it.'),
      h('button.btn', { type: 'button', onclick: signOut }, 'Sign out')));
  }

  function showPicker(schools) {
    const allowed = new Set(schools);
    const cards = APPS.filter((a) => allowed.has(a.school)).map((a) =>
      h('a.acard', { href: a.href, 'data-app': a.school },
        h('h2', a.title), h('p', a.blurb), h('span.go', 'Open →')));
    cards.push(
      h('a.acard', { href: LEADS.href, 'data-app': 'leads' },
        h('h2', LEADS.title), h('p', LEADS.blurb), h('span.go', 'Open →')));
    cards.push(
      h('a.acard', { href: BBPREP.href, 'data-app': 'bbprep' },
        h('h2', BBPREP.title), h('p', BBPREP.blurb), h('span.go', 'Open →')));
    cards.push(
      h('a.acard.staff', { href: STAFF.href, 'data-app': 'staff' },
        h('span.tag', 'Staff site'), h('h2', STAFF.title), h('p', STAFF.blurb), h('span.go', 'Open →')),
      h('a.acard.staff', { href: STUDENT_APP.href, 'data-app': 'student-app', target: '_blank', rel: 'noopener' },
        h('span.tag', 'Student app'), h('h2', STUDENT_APP.title), h('p', STUDENT_APP.blurb), h('span.go', 'Open →')),
      h('a.acard.staff', { href: APP_ADMIN.href, 'data-app': 'app-admin', target: '_blank', rel: 'noopener' },
        h('span.tag', 'Admin'), h('h2', APP_ADMIN.title), h('p', APP_ADMIN.blurb), h('span.go', 'Open →')));
    root.replaceChildren(
      h('header.topbar',
        h('div.brand', h('img', { src: 'assets/logo.png', alt: '' }),
          h('div', h('strong', 'World Class Dojang'), h('small', 'World Class Tae Kwon Do'))),
        h('button.btn.ghost-light', { type: 'button', onclick: signOut }, 'Sign out')),
      h('main.picker#hub-picker',
        h('h1', 'Choose an app'),
        h('p.lede', 'Open a testing app, the Lead Funnel, or the staff site. Each app may ask you to sign in once more.'),
        h('div.cards#hub-cards', cards)));
  }

  async function enter() {
    root.replaceChildren(shell(h('p.muted', 'Loading…')));
    try {
      const { data: { session } } = await sb.auth.getSession();
      if (!session) { await new Promise((resolve) => showLogin(resolve)); return enter(); }
      if (idleExpired()) { await sb.auth.signOut(); try { localStorage.removeItem(ACTIVE_KEY); } catch (e) {} await new Promise((resolve) => showLogin(resolve, '')); return enter(); }
      const { data, error } = await sb.rpc('testing_my_schools');
      if (error) throw error;
      const schools = Array.isArray(data) ? data : [];
      if (!schools.length) { showDenied(); return; }
      touch();
      showPicker(schools);
    } catch (e) {
      root.replaceChildren(shell(h('p.error', 'Could not reach the server. Check the connection.'),
        h('button.btn.primary', { type: 'button', onclick: () => location.reload() }, 'Try again')));
    }
  }

  enter();
})();
