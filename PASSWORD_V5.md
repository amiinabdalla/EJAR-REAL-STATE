# EJAR V5 – Password management
## Deploy
1. Back up the existing Supabase data. Keep current Render environment values unchanged.
2. Upload the changed and new files together in one GitHub commit (see list below). Do not upload any test databases, .env files or credentials.
3. Render build command for manual setup: `pip install -r requirements.txt && python -m py_compile app.py models.py i18n.py admin_features.py security.py password_features.py password_tokens.py && python -m unittest discover -s tests -p 'test_*.py'`.
4. Existing SECRET_KEY, DATABASE_URL, RESEND_API_KEY, EMAIL_FROM, SECURITY_ALERT_EMAIL, and Supabase storage environment variables stay unchanged. Optional PUBLIC_BASE_URL is a trusted HTTPS origin (no path or trailing query). Defaults to Render's RENDER_EXTERNAL_URL or the existing EJAR Render address. Local default is http://127.0.0.1:5000.
5. No new tables or database migrations. Existing browser sessions will be signed out once on deployment; sign in again.
6. ADMIN_PASSWORD now initializes an absent admin only. Changing that environment variable no longer overwrites an existing admin's password on every restart. Keep secure access to the admin account email and backup; change password through the website.

## Test on deployed EJAR
- Use a non-admin test account with the same Gmail address registered in Resend for the testing sender. Never send a password reset to a different account or to SECURITY_ALERT_EMAIL as a substitute.
- Visit /forgot-password, submit the registered email, check inbox/spam and Resend logs. Generic reply intentionally does not guarantee email delivery or disclose account existence.
- Open emailed link, choose and confirm new password. Link expires in 15 minutes. A browser with JavaScript is required to read the URL fragment.
- Try the old password (fails) and new password (works). Try the same reset link again (fails). Test a second logged-in browser, which should be signed out on its next authenticated request.
- Change Password is in the navigation menu while signed in. Provide the current password, then new password and confirmation. Sign in again after changing.
- Check existing property submission, approval, admin notifications and login rate limit. Regular users must not have admin privileges.
- To email arbitrary customers, verify a sender domain in Resend and change EMAIL_FROM to a sender on that domain; current testing sender cannot deliver to arbitrary customers.

## Security and validation
Reset tokens are signed with the app secret, random nonce, expiry and current password hash; password update is conditional on the previous hash, invalidating used links and existing authenticated sessions. Reset token is in the URL fragment, not the HTTP access log. All POST requests use the existing CSRF check. Rate limit by IP and account; responses to recovery requests are generic. Synchronous delivery can still introduce timing differences; not an independent security audit.
Local pure token tests: `python -m unittest discover -s tests -p 'test_*.py'`.
Integration suite (requires installed requirements; isolated temporary SQLite and mocked email): `python tests/password_flow_local.py`.
Production Supabase/Resend integration must be tested on a staging or test account.
Email verification, approval/rejection emails to owners, and 2FA are NOT included in V5 password scope.

## Changed
app.py, i18n.py, render.yaml, templates/login.html, templates/base.html.
## Added
password_features.py, password_tokens.py, templates/forgot_password.html, templates/reset_password.html, templates/change_password.html, static/password_reset.js, tests/test_password_tokens.py, tests/password_flow_local.py, PASSWORD_V5.md.
