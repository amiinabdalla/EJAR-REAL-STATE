# EJAR V8.0 — Search & navigation update
Base: EJAR-REAL-STATE-main (7).zip (23 Dec 2026).

## Install
1. Keep a backup / Git commit of the currently deployed source.
2. Extract this update at the repository root (not in a nested folder).
3. Replace app.py, i18n.py, templates/index.html, templates/property.html,
   test/test_seo_templates.py; add search_v8.py, test/test_search_v8.py and this guide.
4. Commit all changed/new files together. Deploy to staging first. No new
   dependencies, migrations or environment variables are required by V8.0.
5. After verification, deploy via your normal Render process. Roll back
   by reverting the V8.0 commit. Do not replace database or storage files.

## Changes
- Inclusive minimum bedrooms: integer 2 includes stored 2 and 3; unknown
  counts remain unknown. Invalid numbers and reversed price bounds return
  HTTP 400 instead of a misleading result.
- Related filters remain in the URL, and property detail links now carry a
  validated local return path. Share links and canonical URLs stay clean.
- Return to map restores search; sessionStorage attempts to restore selection,
  viewport and scroll in the same tab. No private data is stored.
- Search requests cancel/ignore older responses; loading, retry and clear
  filters are shown in Somali and English.
- Move property title, price and contact ahead of description/map on phones;
  desktop keeps the two-column arrangement. Remove duplicate WhatsApp contact.
- Update two pre-existing stale SEO test expectations from 192x192 to 512x512
  to match the untouched current favicon and base template.

## Important: bedroom data review
The supplied original source ALREADY used an inclusive >= filter on
Property.bedrooms and its legacy migration adds a nullable column. The
actual live records are not present in the ZIP. A title mentioning bedrooms
does not populate that numeric field. The review's zero results may be due
to missing/incorrect numeric records; this is not verified against live data.

An authorized database operator can run this READ-ONLY query in the Supabase
SQL editor to identify approved homes needing verification:

    SELECT id, title, city, neighborhood, bedrooms
    FROM properties
    WHERE status = 'approved'
      AND category IN ('House', 'Apartment')
      AND bedrooms IS NULL
    ORDER BY id;

Confirm room counts with owners. Use the existing edit form to correct
verified facts, then review/approve through the normal moderation workflow
if the edit makes a listing pending. Do not infer room counts from title
text and do not mass-update live records. This patch does not modify records.

## Actual test results
- Python unittest discovery: 17 passed (including 5 new V8 tests).
- Local password flow: 2 passed.
- Local property add/approval/location/filter/edit flow: 1 passed.
- Python compilation and Node syntax-check of rendered index JavaScript: passed.
- Browser visual/interaction test: NOT completed; Chromium binary unavailable
  in the test environment. Real device, browser navigation, viewport restoration
  and map imagery still require manual staging checks.
- Production PostgreSQL/Supabase, Render and live records were not touched.
  Current supplied source supports Supabase Storage and Cloudinary fallback.

## Staging acceptance
- Open /?min_bedrooms=2 (known 2+ bedrooms only).
- Open /?city=Bosaso&status=Rent&max_price=300. Open any listing then
  click Back to map; confirm city/status/price persist. Try browser Back.
- Repeat with Somali language and reload; try map popup details link.
- Verify map center, highlighted card and scroll on return in the same tab.
- Check negative price, min greater than max, no results and Reset.
- Type filters rapidly; latest request should win. Simulate API failure,
  then Retry. On a phone confirm heading/price/contact before map, desktop
  layout remains two-column, and Share copies the clean link.
- Test admin/owner, saved properties, analytics consent, login and private
  document permissions before production.
- Full mobile-first redesign, clustering, PWA, Google sign-in and language
  completion are separate next versions.
