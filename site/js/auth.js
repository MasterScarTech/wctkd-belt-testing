/*
 * Sign-in: the same Supabase accounts as the staff site. Email + password (with the Turnstile check Supabase
 * Auth enforces). No 2-step code in the testing apps. Only the owner / the school's head instructor (or a read-only viewer)
 * gets in: the database decides (rpc testing_can_read), not this file.
 */
(function () {
  const { h } = window.TA_UI;
  const S = window.TA_STORE, sb = S.sb, C = window.TA_CONFIG;
  const ACTIVE_KEY = 'wctkd-testing-last-active-' + S.SCHOOL.toLowerCase();
  let widgetId = null;

  // ----- idle sign-out (12 h without use on this device) -----
  const touch = (() => { let t = 0; return () => { const n = Date.now(); if (n - t > 30000) { t = n; try { localStorage.setItem(ACTIVE_KEY, String(n)); } catch (e) {} } }; })();
  ['pointerdown', 'keydown', 'touchstart', 'scroll'].forEach((ev) => window.addEventListener(ev, touch, { passive: true }));
  function idleExpired() {
    const last = parseInt(localStorage.getItem(ACTIVE_KEY) || '0', 10);
    return last && Date.now() - last > C.IDLE_SIGNOUT_HOURS * 3600 * 1000;
  }

  async function signOut() {
    try { if (S.pending()) await S.flush(); } catch (e) {}
    S.clearLocal(); try { localStorage.removeItem(ACTIVE_KEY); } catch (e) {}
    await sb.auth.signOut(); location.hash = ''; location.reload();
  }

  // Resolves with 'ok' | 'login' | 'denied'
  async function checkSession() {
    const { data: { session } } = await sb.auth.getSession();
    if (!session) return 'login';
    if (idleExpired()) { await sb.auth.signOut(); return 'login'; }
    const { data, error } = await sb.rpc('testing_can_read', { p_school: S.SCHOOL });
    if (error) throw error;
    touch(); return data === true ? 'ok' : 'denied';
  }

  function shell(...kids) {
    const PG = window.TA_PROGRAM;
    return h('main.auth', h('img.auth-logo', { src: 'assets/logo.png', alt: PG.ORG }),
      h('h1', PG.APP), PG.SOLO ? (PG.SHARED ? h('p.school-name', 'Inverness & Hoover') : null) : h('p.school-name', S.SCHOOL), h('p.muted', PG.ORG), ...kids);
  }

  function showLogin(root, onDone, msg) {
    const err = h('p.error', { role: 'alert' }, msg || '');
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

  function showDenied(root) {
    root.replaceChildren(shell(h('p.error', window.TA_PROGRAM.SOLO ? `This login does not have access to the ${window.TA_PROGRAM.APP} app. Only the owner and head instructors can open it.` : `This login does not have access to the ${S.SCHOOL} belt testing app. Head instructors can only open their own school's app.`), h('button.btn', { onclick: signOut }, 'Sign out')));
  }

  // Runs the right screen until the user is in; resolves when signed in with access.
  async function gate(root) {
    for (;;) {
      let s;
      try { s = await checkSession(); } catch (e) { root.replaceChildren(shell(h('p.error', 'Could not reach the server. Check the connection.'), h('button.btn.primary', { onclick: () => location.reload() }, 'Try again'))); await new Promise(() => {}); }
      if (s === 'ok') return;
      await new Promise((resolve) => {
        if (s === 'login') showLogin(root, resolve);
        else { showDenied(root); }
      });
    }
  }

  window.TA_AUTH = { gate, signOut };
})();
