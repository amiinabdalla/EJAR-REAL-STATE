# EJAR Security Center V4

Modified: app.py, render.yaml, templates/_admin_sidebar.html.
New: security.py, templates/admin_security.html, static/security.js, SECURITY_V4.md.
All other original files are unchanged.

Back up the database and current source before deployment. Upload all changed/new files in one commit. Existing Render environment remains unchanged. Build command: `pip install -r requirements.txt && python -m py_compile app.py models.py i18n.py admin_features.py security.py`. Start command unchanged. Startup creates ejar_security_events, ejar_auth_limits and ejar_security_throttle and enables RLS on PostgreSQL. Requires database role with table creation and access permissions. No public policies should be added.

Five auth POST attempts per IP per fixed 900-second window, shared by login and registration, stored in DB. This includes successful attempts. Sixth attempt returns 429. Fixed window begins at first attempt; blocked attempts do not extend it. Shared IPs can affect other users; verify trusted proxy configuration. This is not a complete distributed brute force defense.

Security Center shows latest 100 grouped events and 24-hour counts. Events are deduplicated for five minutes per actor/IP/type. Notices capped globally at ten per five minutes; high-priority email is optional via existing RESEND_API_KEY, EMAIL_FROM, ADMIN_EMAIL. Email failure retains dashboard event; no retry queue. No passwords, raw form bodies or secret keys recorded. Logs retained approximately 30 days, cleanup on later events. Review IP retention in privacy policy. Existing Users page handles manual suspension/restore. No automatic permanent bans.

Test on dummy accounts: admin opens Security Center; ordinary customer receives 403 for page/feed and existing admin/document/edit routes; admin sees grouped alert within 15 seconds without refresh; 6 auth POSTs yield 429; restart service and verify same IP remains limited until window expires; invalid upload rejected and recorded; verify existing listing, notification, document and rejection flows. Email remains untested until configured. No monitoring of requests blocked upstream or direct Supabase access.
