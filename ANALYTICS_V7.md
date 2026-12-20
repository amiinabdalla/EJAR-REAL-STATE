# EJAR V7 – Google Analytics (update only)

Requires the installed V6.1 corrected SEO update. Copy the following into the same paths in GitHub:
- templates/base.html (replace)
- templates/privacy.html (replace)
- static/ejar-analytics.js (new)
- test/test_analytics_templates.py and test/analytics_local.js (optional offline tests)

No changes to app.py, database, Render variables, logo, or Search Console verification.
Google Analytics ID: G-GHR3M3RFLL.

## Before deployment
In Google Analytics > Admin > Data streams > EJAR Website, turn Enhanced measurement OFF.
In Google tag settings, ensure there are no other destinations/tags or automatic data collection rules collecting form text, outbound URLs, search parameters, or user-provided data. Keep Google Signals and advertising personalization off. Do not install the earlier GTM snippet too. Review analytics settings and privacy notice before public launch.

## What works
Visitors can opt in or decline optional Analytics on the home page and approved property detail pages. Admin users and private pages are excluded. Only after consent, a Google tag is loaded and manually sends page_view, whatsapp_click, listing_click, add_property_click, property_filter, map_tab_click, share_click. Events are counts, not confirmation of sales or messages. We use sanitized page paths and generic titles; referral origin only, no form values or contact URL. Anonymous browser identifiers, approximate geographic and device data remain part of Google Analytics. Visitors can revisit Analytics preferences in the public footer; declining disables collection and attempts to remove local analytics cookies.
No heatmaps, session recordings, named customer tracking or EJAR admin analytics panel yet. Analytics counts only consenting browsers and may be blocked by browser tools.

## Test on Render
1. Commit the three required files. Wait for Live.
2. Open homepage in incognito (not admin); see consent box. Decline and confirm no Google Analytics tag request in browser Network tab. Open a private page and verify no tag.
3. Click Analytics preferences > Allow analytics. Visit an approved listing and click WhatsApp (you do not need to send a message).
4. In Google Analytics > Reports > Realtime, look for active user, page_view, whatsapp_click and listing_click. Standard reports may take 24–48 hours. Tag Assistant may need permission before detecting the tag.
5. Test preferences > Decline and confirm no additional data collection. Inspect network requests for private information, then review the privacy notice.

Offline validation: 15 Python unit tests and Node-based simulated browser tests passed; live Render/GA4 network delivery not tested.
