/*
 * Settings for the Belt Testing app. All values are PUBLIC by design (they ship to the browser);
 * Row Level Security in supabase/testing_schema.sql protects the data. Never put a service_role key here.
 * Same Supabase project and Turnstile widget as the World Class Staff site, so the owner signs in with his
 * existing staff-site owner login (email + password + 2-step code).
 */
window.TA_CONFIG = {
  SUPABASE_URL: 'https://YOUR_PROJECT_REF.supabase.co',
  SUPABASE_ANON_KEY: 'YOUR_SUPABASE_PUBLISHABLE_KEY',
  TURNSTILE_SITE_KEY: 'YOUR_TURNSTILE_SITE_KEY',   // the staff site's widget; it also allows *.staff-example.pages.dev
  IDLE_SIGNOUT_HOURS: 12,                            // signed out after this long without use on this device
  TIMEZONE: 'America/Chicago',
};
