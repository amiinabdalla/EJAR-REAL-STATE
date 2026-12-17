"""Run from app root: python tests/password_flow_local.py (isolated SQLite, mocked mail)."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
temporary = tempfile.TemporaryDirectory()
for key in ("RENDER", "DATABASE_URL", "SUPABASE_URL", "SUPABASE_SECRET_KEY", "CLOUDINARY_URL",
            "RENDER_EXTERNAL_URL", "ADMIN_EMAIL", "ADMIN_PASSWORD", "RESEND_API_KEY", "EMAIL_FROM"):
    os.environ.pop(key, None)
os.environ.update(DATA_DIR=temporary.name, SEED_SAMPLES="0", SECRET_KEY="test-secret-only",
                  PUBLIC_BASE_URL="http://127.0.0.1:5000")
from app import app, _ensure_admin
from models import db, User
from sqlalchemy import select
from werkzeug.security import check_password_hash

class PasswordFlow(unittest.TestCase):
    def csrf(self, client, path):
        client.get(path)
        with client.session_transaction() as session:
            return session["_csrf"]

    def post(self, client, path, **fields):
        return client.post(path, data=dict(_csrf=self.csrf(client, path), **fields))

    def test_complete_flow(self):
        email = "test-owner@example.invalid"
        client = app.test_client()
        other = app.test_client()
        old = "test12345"
        initial = self.post(client, "/register", name="Test Owner", email=email, password=old, phone="")
        self.assertEqual(initial.status_code, 302)
        self.assertEqual(self.post(other, "/login", email=email, password=old).status_code, 302)
        self.assertEqual(client.get("/dashboard").status_code, 200)
        with patch("password_features._send", return_value=True) as send:
            anonymous = app.test_client()
            self.assertEqual(self.post(anonymous, "/forgot-password", email=email).status_code, 302)
            args = send.call_args.args
            self.assertEqual(args[0], email)
            token = args[2].split("#", 1)[1].split("\n", 1)[0]
            changed = self.post(anonymous, "/reset-password", token=token, password="newPass123", confirm_password="newPass123")
            self.assertEqual(changed.status_code, 302)
            self.assertEqual(client.get("/dashboard").status_code, 302)
            self.assertEqual(other.get("/dashboard").status_code, 302)
            self.assertEqual(self.post(anonymous, "/reset-password", token=token, password="another123", confirm_password="another123").status_code, 400)
            self.assertEqual(self.post(client, "/login", email=email, password="newPass123").status_code, 302)
            self.assertEqual(self.post(client, "/change-password", current_password="newPass123", password="thirdPass123", confirm_password="thirdPass123").status_code, 302)
            with app.app_context():
                user = db.session.scalar(select(User).where(User.email == email))
                self.assertTrue(check_password_hash(user.password_hash, "thirdPass123"))
            self.assertEqual(self.post(client, "/login", email=email, password="thirdPass123").status_code, 302)
            blocked = app.test_client()
            self.assertEqual(blocked.post("/forgot-password", data={"email":email}).status_code, 400)

    def test_admin_password_not_reset_at_restart(self):
        from werkzeug.security import generate_password_hash
        with app.app_context():
            admin = db.session.scalar(select(User).where(User.email == "admin@bosaso.local"))
            admin.password_hash = generate_password_hash("new-admin-pass")
            db.session.commit()
            os.environ["ADMIN_EMAIL"] = admin.email
            os.environ["ADMIN_PASSWORD"] = "original-bootstrap-pass"
            try:
                _ensure_admin()
                self.assertTrue(check_password_hash(admin.password_hash, "new-admin-pass"))
            finally:
                os.environ.pop("ADMIN_EMAIL", None)
                os.environ.pop("ADMIN_PASSWORD", None)

if __name__ == "__main__":
    try:
        unittest.main()
    finally:
        temporary.cleanup()
