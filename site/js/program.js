/*
 * Program settings: what differs between the Tae Kwon Do belt testing apps (Inverness, Hoover) and the Kumdo testing app.
 * Picked from window.TA_SCHOOL (written by tools/deploy.sh). Everything else (data layer, groups, board, review, days) is shared.
 * Kumdo stores its four grades in the same columns: grade_forms = Form, grade_defense = Gyukkum/Partner Defenses,
 * grade_sparring = Sparring, grade_breaking = Dynamic Cut. Its sash lives in the belt / belt_override columns.
 */
(function () {
  const KUMDO = window.TA_SCHOOL === 'Kumdo', BBL = window.TA_SCHOOL === 'BBL';
  const TKD = {
    KUMDO: false, BBL: false, SOLO: false, SHARED: false, CANON_RANK: false, APP: 'Belt Testing', ORG: 'World Class Tae Kwon Do', RANK: 'belt', RANK_CAP: 'Belt', ONE_TIME: false,
    PLACE: window.TA_SCHOOL, STUDENTS_TAB: 'No time',
    GRADE_LABELS: ['Forms', 'Self-Defense', 'Sparring', 'Board Breaking'],
    ANSWERS: [['enjoy', 'Enjoys most'], ['challenge', 'Most challenging'], ['goal', 'Goal'], ['parent_note', 'Parent note']],
    // CSV field -> header prefix (lower case, letters and digits only). Order matters: 'currentbeltsize' is tested before 'currentbelt'.
    CSV_COLUMNS: [
      ['completed', 'completedon'], ['first', 'studentfirstname'], ['last', 'studentlastname'], ['email', 'studentemail'],
      ['phone', 'mobilephone'], ['belt_size', 'currentbeltsize'], ['belt', 'currentbelt'], ['age', 'studentsage'],
      ['fee', 'testingfee'], ['enjoy', 'whatdoyouenjoy'], ['challenge', 'whatdoyoufindmostchallenging'],
      ['goal', 'whatisyourgoal'], ['parent', 'forparents'], ['group', 'selectyourtestinggroup'],
    ],
    CSV_REQUIRED: ['first', 'last', 'belt', 'group'],
  };
  const KUM = {
    KUMDO: true, BBL: false, SOLO: true, SHARED: false, CANON_RANK: false, APP: 'Kumdo Testing', ORG: 'World Class Dojang', RANK: 'sash', RANK_CAP: 'Sash', ONE_TIME: true,
    PLACE: 'Kumdo', STUDENTS_TAB: 'Students',
    GRADE_LABELS: ['Form', 'Gyukkum/Partner Defenses', 'Sparring', 'Dynamic Cut'],
    ANSWERS: [['enjoy', 'Enjoys most about Kumdo'], ['challenge', 'Most challenging'], ['goal', 'Continuing next semester?'], ['parent_note', 'Feedback']],
    // Kumdo sign-up export: no testing time, payment or size columns. "Kumdo Level" is the sash.
    CSV_COLUMNS: [
      ['completed', 'completedon'], ['first', 'participantstudentfirstname'], ['last', 'participantlastname'], ['email', 'participantemail'],
      ['age', 'studentsage'], ['belt', 'selectyourcurrentkumdolevel'], ['enjoy', 'whatdoyouenjoy'], ['challenge', 'whatdoyoufindmostchallenging'],
      ['goal', 'areyouplanningtocontinue'], ['parent', 'youarewelcometogive'],
    ],
    CSV_REQUIRED: ['first', 'last', 'belt'],
  };
  // Black Belt Level testing: ONE app shared by both schools (school 'BBL'; each student's own school in home_school).
  // Six testing times (tabs), levels instead of belts, grades Forms / Striking/Self-defense / Sparring / Breaking.
  const BB = {
    KUMDO: false, BBL: true, SOLO: true, SHARED: true, CANON_RANK: true, APP: 'Black Belt Level Testing', ORG: 'World Class Tae Kwon Do',
    RANK: 'level', RANK_CAP: 'Level', ONE_TIME: false, PLACE: 'Black Belt Level', STUDENTS_TAB: 'No time',
    HOME_SCHOOLS: ['Inverness', 'Hoover'],
    GRADE_LABELS: ['Forms', 'Striking/Self-defense', 'Sparring', 'Breaking'],
    ANSWERS: [['goal', 'Reflection']],
    // Two sign-up exports (Inverness and Hoover word their headers differently): each field accepts a list of header prefixes.
    CSV_COLUMNS: [
      ['completed', 'completedon'], ['first', ['studentstudentsfirstname', 'studentfirstname']], ['last', ['studentlastname', 'lastname']],
      ['email', ['studentemail', 'emailaddress']], ['age', 'studentsage'], ['belt', 'selectyourcurrentdanandlevel'], ['fee', 'testingfee'],
      ['group', ['pleasechooseyourtestingtime', 'blackbeltleveltestingwilltakeplace']], ['goal', 'writeyour'],
    ],
    CSV_REQUIRED: ['first', 'last', 'belt'],
    // Header that only one school's form has -> that school (the Import tab can override)
    CSV_HOME_HINTS: [['blackbeltleveltestingwilltakeplace', 'Hoover'], ['pleasechooseyourtestingtime', 'Inverness']],
  };
  window.TA_PROGRAM = BBL ? BB : KUMDO ? KUM : TKD;
})();
