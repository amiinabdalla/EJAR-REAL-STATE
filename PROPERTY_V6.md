# EJAR V6 — Advanced Property and Location Management

## What's included
- Add/Edit form for House, Apartment, Land and Commercial; optional numeric details and category-specific fields.
- Bedrooms, bathrooms, living rooms, size m², floors / floor number, plot length/width, parking, furnishing, electricity, water, availability/date, rental deposit, street, landmarks.
- Structured listing details and searchable filters (minimum rooms and area, furnishing, availability and checked locations).
- Device GPS button (requires a secure browser context and user permission); manual marker and existing OpenStreetMap, Esri and Google Maps links retained.
- Separate admin location review action; staff must independently check the true location before confirming. GPS is an estimate, not proof. Changing listing coordinates, city, neighborhood, street or landmarks clears location verification. Existing ownership verification is separate.
- Admin can close existing listings without deleting them, including demo data.
- Existing V5 password management, login controls, email alerts, private documents, user accounts and original properties preserved.

## Deployment (existing website)
1. Back up Supabase PostgreSQL database first. Keep the current Render environment variables and SECRET_KEY.
2. Upload all files in the Update Only ZIP together, preserving folders; do not overwrite unchanged user files. Note the repository's existing tests folder is named **test/** (not tests/).
3. Option A (normal): on application startup _ensure_columns() automatically adds 18 nullable columns to properties. No destructive statements. This needs ALTER TABLE privileges on the existing database.
4. Option B (if you prefer manual migration or Render lacks DDL permissions): open Supabase SQL Editor and run the contents of migrations/006_property_details.sql once before deployment. The SQL uses IF NOT EXISTS and a transaction. Do not drop tables or reset your database.
5. Optional Render Build Command: `pip install -r requirements.txt && python -m py_compile app.py models.py i18n.py admin_features.py security.py password_features.py password_tokens.py property_v6.py && python -m unittest discover -s test -p 'test_*.py'`. If the dashboard build command is manually set, changing render.yaml alone may not change that setting.
6. Commit and deploy once. Existing listings have blank new details, not invented values. No additional environment variables are required.
7. Before public launch, use the admin dashboard to close sample properties after verifying they are demo records, then verify real listings. Default sample seeding is now off; set SEED_SAMPLES=0 in Render if it was previously set to 1. V6 does not automatically delete/hide existing demo records.

## Test checklist
- Owner: create a test house, fill rooms, price, size, availability, water and street; select GPS or manual location; submit.
- Admin: open the listing, check actual location separately, confirm location, approve. Check the public details and filters.
- Edit test listing: change location as owner; location verification clears and listing returns to pending (existing moderation behavior).
- Try Land form: bedroom/furnishing controls hide; length/width appear; Rental deposit is only for Rent.
- Test GPS on phone while physically at a property and compare the pin with the known location. Denied GPS permission should allow manual selection.
- Test existing V5 reset/change and email notifications; confirm private document access remains admin-only.
- Delete/close test listing after testing if desired.

## Testing done
Nine Python unit tests passed (five V6, four V5), including an actual isolated SQLite schema migration preserving a legacy row; Python syntax and Jinja syntax; rendered Add/Edit, homepage and property scripts passed Node syntax check. No live database changes made. Flask, SQLAlchemy and PostgreSQL dependencies were not available in this environment; the full integration tests are provided but not run. A real staging / Render deployment is still necessary before launch.
Optional local integration tests, after installing requirements, use only temporary SQLite:
`python test/property_flow_local.py` and `python test/password_flow_local.py`.

## Limits and decisions
The new details are optional to preserve existing submissions; missing details are shown as unspecified or omitted, never invented. The admin confirms location manually, not by GPS alone. GPS coordinates are public once listed (as in V5), so owner should consent and review the public pin. The availability date is manually entered. Resend domain/customer emails and 2FA remain separate future work. This is not a production security audit.
