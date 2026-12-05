/*
 * Belt order and look, and the testing time slots. Edit THIS file to change either.
 * rank: low to high. base/stripes/split are only for the little belt picture on the chip (the label is
 * always the exact text from the form). "X Stripe" = the belt below X with a stripe of X's color.
 */
(function () {
  const BELTS = [
    { name: 'LT Black Stripe/Split Yellow', rank: 1,  base: '#FFFFFF', split: '#F6D21B', stripes: ['#000000'] },
    { name: 'Yellow',               rank: 2,  base: '#F6D21B', stripes: [] },
    { name: 'Green Stripe',         rank: 3,  base: '#F6D21B', stripes: ['#1E9E4A'] },
    { name: 'Green',                rank: 4,  base: '#1E9E4A', stripes: [] },
    { name: 'Blue Stripe',          rank: 5,  base: '#1E9E4A', stripes: ['#1F5FD0'] },
    { name: 'Blue',                 rank: 6,  base: '#1F5FD0', stripes: [] },
    { name: 'Red Stripe',           rank: 7,  base: '#1F5FD0', stripes: ['#D03040'] },
    { name: 'Red',                  rank: 8,  base: '#D03040', stripes: [] },
    { name: 'Black Stripe',         rank: 9,  base: '#D03040', stripes: ['#000000'] },
    { name: 'Double Black Stripe',  rank: 10, base: '#D03040', stripes: ['#000000', '#000000'] },
    { name: 'Black Belt',           rank: 11, base: '#000000', stripes: [] },
  ];
  // Kumdo sashes, lowest to highest (the owner, Nov 11 2026). "No Sash" = an empty, outlined swatch.
  const SASHES = [
    { name: 'No Sash',      rank: 1,  base: '#FFFFFF', stripes: [], none: true },
    { name: 'White',        rank: 2,  base: '#FFFFFF', stripes: [] },
    { name: 'Yellow',       rank: 3,  base: '#F6D21B', stripes: [] },
    { name: 'Green Stripe', rank: 4,  base: '#F6D21B', stripes: ['#1E9E4A'] },
    { name: 'Green',        rank: 5,  base: '#1E9E4A', stripes: [] },
    { name: 'Blue Stripe',  rank: 6,  base: '#1E9E4A', stripes: ['#20C0F0'] },
    { name: 'Blue',         rank: 7,  base: '#20C0F0', stripes: [] },
    { name: 'Red Stripe',   rank: 8,  base: '#20C0F0', stripes: ['#D03040'] },
    { name: 'Red',          rank: 9,  base: '#D03040', stripes: [] },
    { name: 'Black Stripe', rank: 10, base: '#D03040', stripes: ['#000000'] },
    { name: 'Black',        rank: 11, base: '#000000', stripes: [] },
  ];
  // Black Belt levels, lowest to highest (the owner, Nov 11 2026). Swatch: black belt with the tip colour(s) at the end.
  const TIP = { White: '#FFFFFF', Yellow: '#F6D21B', Green: '#1E9E4A', Blue: '#20C0F0', Red: '#D03040', Black: '#000000' };
  const TIPS = ['No Tip', 'White Tip', 'Yellow Tip', 'Green Tip', 'Blue Tip', 'Red Tip', 'Black Tip',
    'Black & White Tips', 'Black & Yellow Tips', 'Black & Green Tips', 'Black & Blue Tips', 'Black & Red Tips', 'Black & Black Tips'];
  const LEVELS = [];
  [['1st', 6], ['2nd', 9], ['3rd', 12], ['4th', 12]].forEach(([dan, top]) => {
    for (let i = 0; i <= top; i++) {
      const tip = TIPS[i], colours = tip === 'No Tip' ? [] : tip.replace(/ Tips?$/, '').split(' & ').map((c) => TIP[c]);
      LEVELS.push({ name: `${dan} Dan Level ${i} - ${tip}`, rank: LEVELS.length + 1, base: '#000000', stripes: colours.reverse(), dan });
    }
  });
  const KUMDO = !!(window.TA_PROGRAM && window.TA_PROGRAM.KUMDO), BBL = !!(window.TA_PROGRAM && window.TA_PROGRAM.BBL);
  if (KUMDO) BELTS.splice(0, BELTS.length, ...SASHES);
  if (BBL) BELTS.splice(0, BELTS.length, ...LEVELS);
  const UNKNOWN_RANK = 999;
  // Levels: also ignore "and" vs "&", "Tip" vs "Tips" and a missing dash ("3rd Dan Level 12 Black & Black Tips").
  const norm = (s) => { let t = String(s || '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
    if (BBL) t = t.replace(/\band\b/g, ' ').replace(/\btips\b/g, 'tip').replace(/\s+/g, ' ').trim(); return t; };
  const byNorm = new Map(BELTS.map((b) => [norm(b.name), b]));
  // Also accept the common short spellings so a small typo in the form does not flag a student.
  const ALIASES = BBL ? {} : KUMDO ? { 'none': 'No Sash', 'no': 'No Sash', 'nosash': 'No Sash', 'no sash yet': 'No Sash', 'white sash': 'White', 'yellow sash': 'Yellow',
                    'green sash': 'Green', 'blue sash': 'Blue', 'red sash': 'Red', 'black sash': 'Black', 'green stripe sash': 'Green Stripe',
                    'blue stripe sash': 'Blue Stripe', 'red stripe sash': 'Red Stripe', 'black stripe sash': 'Black Stripe' } : { 'split yellow': 'LT Black Stripe/Split Yellow', 'lt black stripe': 'LT Black Stripe/Split Yellow',
                    'little tiger black stripe': 'LT Black Stripe/Split Yellow', 'black': 'Black Belt', 'yellow belt': 'Yellow',
                    'green belt': 'Green', 'blue belt': 'Blue', 'red belt': 'Red', 'double black stripes': 'Double Black Stripe',
                    'black stripes': 'Black Stripe', 'red stripes': 'Red Stripe', 'green stripes': 'Green Stripe', 'blue stripes': 'Blue Stripe' };
  Object.entries(ALIASES).forEach(([k, v]) => byNorm.set(k, byNorm.get(norm(v))));

  function beltInfo(text) {
    const b = byNorm.get(norm(text));
    return b ? { known: true, rank: b.rank, belt: b } : { known: false, rank: UNKNOWN_RANK, belt: null };
  }

  // Time slots: key is stored in the database (testing_students.slot).
  const SLOTS = KUMDO ? [] : BBL ? [
    { key: 'b400', label: '4:00 pm', long: '4:00 pm' }, { key: 'b445', label: '4:45 pm', long: '4:45 pm' },
    { key: 'b530', label: '5:30 pm', long: '5:30 pm' }, { key: 'b615', label: '6:15 pm', long: '6:15 pm' },
    { key: 'b700', label: '7:00 pm', long: '7:00 pm' }, { key: 'b745', label: '7:45 pm', long: '7:45 pm · Instructors' },
  ] : [   // Kumdo has one testing time: every student has slot '' and there are no time tabs
    { key: '4pm', label: '4 PM', long: '4 PM · Children' },
    { key: '5pm', label: '5 PM', long: '5 PM · Children' },
    { key: '6pm', label: '6 PM', long: '6 PM · Children' },
    { key: '7pm', label: '7 PM', long: '7 PM · Adults & Families' },
    { key: 'makeup', label: 'Make-up', long: 'Make-up tests' },
  ];
  // Map the form's "Select Your Testing Group" answer to a slot key. '' = not recognised (flagged in the app).
  function slotFromForm(text) {
    const t = String(text || '').toLowerCase();
    if (BBL) {   // "1st Dan Option 1: 4:00 p.m.", "4:00 - 1st Dan Option", "Instructors: 7:45 p.m."; blank / "unable to make that date" -> no time
      if (/unable/.test(t)) return '';
      const m = t.match(/\b([4-7]):([0-5]\d)\b/); const k = m ? 'b' + m[1] + m[2] : '';
      return SLOTS.some((s) => s.key === k) ? k : '';
    }
    if (/make[\s-]*up/.test(t)) return 'makeup';
    const m = t.match(/^\s*(\d{1,2})\s*pm/);
    if (m && SLOTS.some((s) => s.key === m[1] + 'pm')) return m[1] + 'pm';
    return '';
  }
  const slotLabel = (key) => (SLOTS.find((s) => s.key === key) || { label: KUMDO ? '' : 'No time' }).label;

  // Order used everywhere: lowest belt first, then youngest, then name.
  function compareStudents(a, b) {
    const bo = (x) => (window.TA_STORE ? window.TA_STORE.beltOf(x) : x.belt);   // a belt corrected in the app wins
    const ra = beltInfo(bo(a)).rank, rb = beltInfo(bo(b)).rank;
    if (ra !== rb) return ra - rb;
    const aa = a.age == null ? 999 : a.age, ab = b.age == null ? 999 : b.age;
    if (aa !== ab) return aa - ab;
    return (a.last_name + ' ' + a.first_name).localeCompare(b.last_name + ' ' + b.first_name);
  }

  window.TA_BELTS = { BELTS, SLOTS, UNKNOWN_RANK, beltInfo, slotFromForm, slotLabel, compareStudents };
})();
