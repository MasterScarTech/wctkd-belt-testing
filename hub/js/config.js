/*
 * Settings for the World Class Dojang hub. All values are PUBLIC by design (they ship to the browser).
 * Access is decided by the database (testing_my_schools), not this file. Never put a service_role key here.
 * Same Supabase project and Turnstile widget as the World Class Staff site and the testing apps.
 */
window.HUB_CONFIG = {
  SUPABASE_URL: 'https://YOUR_PROJECT_REF.supabase.co',
  SUPABASE_ANON_KEY: 'YOUR_SUPABASE_PUBLISHABLE_KEY',
  TURNSTILE_SITE_KEY: 'YOUR_TURNSTILE_SITE_KEY',
  IDLE_SIGNOUT_HOURS: 12,
};
