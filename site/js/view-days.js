/*
 * Testing Days: the events a school runs (e.g. "November 2026"). One is ACTIVE (the app opens on it); archived days are
 * read-only and can be opened to look at (overview, groups, Instructor Review, print). Archiving / starting a new day:
 * owner and that school's head instructor only (the database checks it too).
 * A new testing day starts completely empty: nothing carries over from an earlier day.
 */
(function () {
  const { h, toast, fmtChicago } = window.TA_UI;
  const S = window.TA_STORE;
  const fmtDate = (d) => d ? new Intl.DateTimeFormat('en-US', { timeZone: 'UTC', month: 'short', day: 'numeric', year: 'numeric' }).format(new Date(d + 'T00:00:00Z')) : '';
  const defaultName = () => new Intl.DateTimeFormat('en-US', { timeZone: window.TA_CONFIG.TIMEZONE, month: 'long', year: 'numeric' }).format(new Date());

  function render(root) {
    const days = S.state.days, active = days.find((d) => d.status === 'active') || null, archived = days.filter((d) => d.status === 'archived');
    const can = S.state.canEdit;
    const err = h('p.error', { role: 'alert' });

    const form = (hasActive) => {
      const name = h('input#nd-name', { type: 'text', value: hasActive ? '' : defaultName(), maxlength: 60, required: true, placeholder: 'e.g. December 2026', autocomplete: 'off' });
      const date = h('input#nd-date', { type: 'date' });
      const go = h('button#nd-create.btn.primary', { type: 'button', onclick: async () => {
        err.textContent = '';
        const n = name.value.trim(); if (!n) { err.textContent = 'Give the testing day a name'; name.focus(); return; }
        if (active && !window.confirm(`Start “${n}”?\n\nThis archives “${active.name}” (it becomes read-only, you can still view it) and starts an empty testing day: no students, groups, grades or notes carry over.`)) return;
        go.disabled = true;
        try { await S.newDay(n, date.value || null, !!active); location.hash = '#/slot/4pm'; toast(`Started “${n}”`); }
        catch (e) { err.textContent = e.message; go.disabled = false; }
      } }, active ? 'Archive current and start new day' : 'Start testing day');
      return h('div.nd-form', h('label.field', { for: 'nd-name' }, h('span', 'Name'), name), h('label.field', { for: 'nd-date' }, h('span', 'Date', h('em', ' (optional)')), date), go);
    };

    let activeCard;
    if (!active) {
      activeCard = h('div.day-card.none', h('h3', 'No active testing day'),
        h('p.muted', can ? 'Start a testing day to add students, import a CSV, make groups and grade. Each testing day starts empty.' : 'Nothing is active right now.'),
        can ? form(false) : null);
    } else {
      const newBox = h('div#nd-box', { hidden: true }, h('p.muted', `Starting a new testing day archives “${active.name}” and begins with nothing: no students, groups, grades or notes carry over.`), form(true));
      activeCard = h('div.day-card.on', h('div.day-title', h('span.badge.on', 'Active'), h('h3', active.name), active.event_date ? h('span.muted', fmtDate(active.event_date)) : null),
        h('p.muted', `${S.state.day && S.state.day.id === active.id ? `${S.state.students.length} students · ${S.state.groups.length} groups` : 'Open it to see its students'}`),
        h('div.day-actions', h('a.btn.small', { href: '#/slot/4pm', onclick: () => { if (S.state.day.id !== active.id) S.viewDay(null); } }, 'Open'),
          can ? h('button#archive-day.btn.small.danger', { type: 'button', onclick: async () => {
            if (!window.confirm(`Archive “${active.name}”?\n\nIt becomes read-only: you can still view it (overview, groups, Instructor Review, print) but nothing in it can be changed. There will be no active testing day until you start a new one.`)) return;
            try { await S.archiveDay(active.id); toast(`Archived “${active.name}”`); } catch (e) { err.textContent = e.message; }
          } }, 'Archive testing day') : null,
          can ? h('button#new-day.btn.small', { type: 'button', onclick: () => { newBox.hidden = !newBox.hidden; if (!newBox.hidden) document.getElementById('nd-name').focus(); } }, 'New testing day…') : null),
        newBox);
    }

    root.replaceChildren(h('section.days',
      h('div.page-head', h('h2', 'Testing Days'), h('p.muted', `${S.SCHOOL} · each testing day keeps its own students, groups, grades and notes`)),
      err, activeCard,
      h('div.archived', h('h3', 'Archived testing days'),
        archived.length ? h('div.day-list', archived.map((d) => h('div.day-card.arch', { dataset: { id: d.id } },
          h('div.day-title', h('span.badge', 'Archived'), h('h4', d.name), d.event_date ? h('span.muted', fmtDate(d.event_date)) : null),
          h('span.muted.small', d.archived_at ? 'Archived ' + fmtChicago(d.archived_at) : ''),
          h('button.btn.small.view-archived', { type: 'button', onclick: async () => { await S.viewDay(d.id); location.hash = '#/slot/4pm'; } }, 'View (read-only)'))))
          : h('p.muted', 'None yet. A testing day you archive shows up here and stays viewable.'))));
  }
  window.TA_VIEWS = Object.assign(window.TA_VIEWS || {}, { days: render });
})();
