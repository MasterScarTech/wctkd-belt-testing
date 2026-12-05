/* Small DOM + formatting helpers shared by every view. */
(function () {
  // h('div.card#id', { onclick, dataset:{}, style:'' }, child, 'text', [children]...)
  function h(sel, attrs, ...kids) {
    const m = sel.match(/^([a-z0-9]*)((?:[.#][\w-]+)*)$/i);
    const el = document.createElement(m[1] || 'div');
    (m[2].match(/[.#][\w-]+/g) || []).forEach((t) => { if (t[0] === '.') el.classList.add(t.slice(1)); else el.id = t.slice(1); });
    if (attrs && (typeof attrs !== 'object' || attrs.nodeType || Array.isArray(attrs))) { kids.unshift(attrs); attrs = null; }
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v == null || v === false) continue;
      if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
      else if (k === 'dataset') Object.assign(el.dataset, v);
      else if (k === 'class') v.split(' ').filter(Boolean).forEach((c) => el.classList.add(c));
      else if (k === 'value') el.value = v;
      else if (k === 'checked' || k === 'disabled' || k === 'selected') { if (v) el[k] = true; }
      else el.setAttribute(k, v === true ? '' : v);
    }
    const add = (k) => { if (k == null || k === false) return; if (Array.isArray(k)) k.forEach(add); else el.append(k.nodeType ? k : document.createTextNode(String(k))); };
    kids.forEach(add);
    return el;
  }

  function fmtChicago(iso, opts) {
    if (!iso) return '';
    return new Intl.DateTimeFormat('en-US', Object.assign({ timeZone: window.TA_CONFIG.TIMEZONE, month: 'short', day: 'numeric', year: 'numeric', hour: 'numeric', minute: '2-digit' }, opts))
      .format(new Date(iso)) + ' CT';
  }

  function debounce(fn, ms) { let t; const d = (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; d.flush = (...a) => { clearTimeout(t); fn(...a); }; return d; }

  function toast(msg, kind) {
    let box = document.getElementById('toasts');
    if (!box) { box = h('div#toasts', { role: 'status', 'aria-live': 'polite' }); document.body.append(box); }
    const t = h('div.toast' + (kind ? '.' + kind : ''), msg); box.append(t);
    setTimeout(() => t.remove(), kind === 'bad' ? 7000 : 3500);
  }

  const fullName = (s) => `${s.first_name} ${s.last_name}`.trim();
  window.TA_UI = { h, fmtChicago, debounce, toast, fullName };
})();
