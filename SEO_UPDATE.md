# EJAR — Google Branding & SEO update (V6.1)

This ZIP contains complete replacement files only for the SEO changes and a new asset/test. Keep all other repository files unchanged.

## Copy these paths into GitHub
- app.py (modified)
- templates/base.html (modified; current Google verification meta tag retained)
- templates/index.html (modified)
- templates/property.html (modified)
- static/favicon-google.png (new; 192x192 PNG made from the existing official EJAR logo)
- test/test_seo_templates.py (new; optional but recommended)

SEO_UPDATE.md is documentation only. Keep the existing static/ejar-logo.jpg and all other static files. Old favicon files can stay.

## Changes
- Homepage WebSite and Organization JSON-LD: preferred site name EJAR Real Estate; alternate name EJAR.
- Localized homepage title, description and visible heading; property title branding.
- Square PNG favicon; Open Graph image now points to the existing logo JPG instead of missing logo.png. Property photos remain the OG image for approved properties.
- Canonical tags and sitemap/robots URLs use the existing trusted configured origin (PUBLIC_BASE_URL, then RENDER_EXTERNAL_URL, then the existing production fallback). Public property pages get canonical URLs only when approved; other non-public templates receive noindex. Existing authorization remains unchanged. Robots is not a security feature.
- No database changes or new dependencies. No change to environment variables required if the existing URL configuration is correct.

## Deploy & verify
1. Commit all six source/asset/test files in one deployment; do not replace folders with only the new files.
2. Wait for Render deployment status Live.
3. Open https://ejar-real-state.onrender.com/static/favicon-google.png; confirm EJAR emblem is visible.
4. Open the homepage and view page source; confirm WebSite, EJAR Real Estate, favicon link and existing verification tag.
5. Open https://ejar-real-state.onrender.com/sitemap.xml and robots.txt; confirm the public origin is correct. Ensure no sample homes are published as genuine listings. Close old demo listings if appropriate.
6. Test homepage, property detail, login and admin. In Search Console select URL Inspection → Test Live URL → Request Indexing for the homepage once. Keep existing sitemap and verification.
7. Wait for Google to recrawl. Google independently chooses site name, favicon, snippet and ranking; the new site name or icon is not guaranteed. The onrender.com URL remains until a custom domain is connected.

## Tests
12 offline unit tests passed (9 existing + 3 new SEO tests). All Python files compile and all Jinja templates parse. The new tests render the English/Somali homepage, approved/pending property templates, and confirm favicon dimensions. Full Flask/SQLAlchemy/PostgreSQL integration was not run because the sandbox lacks the Flask/SQLAlchemy dependencies. No production changes made.
