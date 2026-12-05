#!/bin/bash
# Deploy ONE app: tools/deploy.sh Inverness | Hoover | Kumdo | BBL | Hub
# Kumdo -> https://kumdo-testing.example.com (Pages project kumdo-testing, production ONLY; never the staff-example project)
# BBL   -> https://bbl-testing.example.com   (Pages project bbl-testing, production ONLY; Black Belt Level testing, shared by both schools)
# Hub   -> https://example.com (and www); Pages project dojang-hub, production ONLY; login-protected app picker
# Primary (once DNS and Turnstile are set):
#   Inverness -> https://inverness-testing.example.com  (Pages project inverness-testing, production)
#   Hoover    -> https://hoover-testing.example.com     (Pages project hoover-testing, production)
# Legacy preview, still updated so existing bookmarks keep working:
#   https://<school>-testing.staff-example.pages.dev
# The staff site itself (staff-example branch main, staff.example.com) is not touched.
# Needs wrangler 4 in $WRANGLER_DIR (default /tmp/wr4, `npm i wrangler@4`) and a wrangler OAuth login or CLOUDFLARE_API_TOKEN.
set -euo pipefail
SCHOOL="${1:?usage: deploy.sh Inverness|Hoover|Kumdo|BBL|Hub}"
case "$SCHOOL" in Inverness|Hoover|Kumdo|BBL|Hub) ;; BlackBelt) SCHOOL=BBL ;; *) echo "app must be Inverness, Hoover, Kumdo, BBL or Hub" >&2; exit 1;; esac
if [ "$SCHOOL" = Hub ]; then PROJECT=dojang-hub; else PROJECT="$(echo "$SCHOOL" | tr 'A-Z' 'a-z')-testing"; fi
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export CLOUDFLARE_ACCOUNT_ID="${CLOUDFLARE_ACCOUNT_ID:-YOUR_CLOUDFLARE_ACCOUNT_ID}"
WR="${WRANGLER_DIR:-/tmp/wr4}/node_modules/.bin/wrangler"
STAGE="$(mktemp -d)"; trap 'rm -rf "$STAGE"' EXIT
mkdir -p "$STAGE/public" "$STAGE/node_modules/.cache"; echo '{"private": true}' > "$STAGE/package.json"   # wrangler keeps its cache under here
if [ "$SCHOOL" = Hub ]; then
  cp -r "$ROOT/hub/." "$STAGE/public/"
else
  cp -r "$ROOT/site/." "$STAGE/public/"
  printf "window.TA_SCHOOL = '%s';\n" "$SCHOOL" > "$STAGE/public/js/school.js"
fi
if [ "$SCHOOL" = Kumdo ]; then   # page title / home-screen name before the app's JS runs
  sed -i -e 's/Belt Testing · World Class Tae Kwon Do/Kumdo Testing · World Class Dojang/' -e 's/content="Belt Testing"/content="Kumdo Testing"/' \
         -e 's/Belt Testing needs JavaScript/Kumdo Testing needs JavaScript/' "$STAGE/public/index.html"
  sed -i -e 's/"World Class Belt Testing"/"World Class Kumdo Testing"/' -e 's/"Belt Testing"/"Kumdo Testing"/' "$STAGE/public/manifest.webmanifest"
fi
if [ "$SCHOOL" = BBL ]; then
  sed -i -e 's/Belt Testing · World Class Tae Kwon Do/Black Belt Level Testing · World Class Tae Kwon Do/' -e 's/content="Belt Testing"/content="BB Level Testing"/' \
         -e 's/Belt Testing needs JavaScript/Black Belt Level Testing needs JavaScript/' "$STAGE/public/index.html"
  sed -i -e 's/"World Class Belt Testing"/"World Class Black Belt Level Testing"/' -e 's/"Belt Testing"/"BB Level Testing"/' "$STAGE/public/manifest.webmanifest"
fi
# never ship a student name
if grep -rqE "Penarrubia|Gonzalez" "$STAGE/public" 2>/dev/null; then echo "Refusing to deploy: student names found in site files" >&2; exit 1; fi
cd "$STAGE"
"$WR" pages deploy public --project-name "$PROJECT" --branch main --commit-dirty=true
# legacy preview URLs exist only for the two TKD schools; Kumdo, BBL, and the hub are never put on the staff site's project
if [ "$SCHOOL" != Kumdo ] && [ "$SCHOOL" != BBL ] && [ "$SCHOOL" != Hub ]; then "$WR" pages deploy public --project-name staff-example --branch "$PROJECT" --commit-dirty=true; fi
