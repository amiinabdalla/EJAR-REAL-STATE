"""EJAR password recovery and authenticated password change."""
import hashlib
import hmac
import os

import requests
from flask import current_app, flash, g, redirect, render_template, request, session, url_for
from sqlalchemy import select, update
from werkzeug.security import check_password_hash, generate_password_hash

from models import User, db
from admin_features import suspended
from security import client_ip, rate_limited, reset_login_limit
from password_tokens import issue_token, session_stamp, token_user_id, trusted_origin, verify_token


def _send(recipient, subject, body):
    key = os.getenv("RESEND_API_KEY", "").strip()
    sender = os.getenv("EMAIL_FROM", "").strip()
    if not key or not sender:
        current_app.logger.warning("Password email not configured")
        return False
    try:
        response = requests.post(
            "https://api.resend.com/emails",
            headers={"Authorization": "Bearer " + key},
            json={"from": sender, "to": [recipient], "subject": subject, "text": body},
            timeout=8,
        )
        response.raise_for_status()
        return True
    except requests.RequestException as exc:
        status = getattr(getattr(exc, "response", None), "status_code", None)
        current_app.logger.warning("Password email delivery failed (HTTP %s)", status or "unavailable")
        return False


def set_session_identity(user):
    session["user_id"] = user.id
    session["auth_stamp"] = session_stamp(current_app.secret_key, user.id, user.password_hash)


def valid_session_identity(user):
    value = session.get("auth_stamp", "")
    return isinstance(value, str) and hmac.compare_digest(
        value, session_stamp(current_app.secret_key, user.id, user.password_hash))


def _new_password_valid(password, confirm):
    return 8 <= len(password) <= 200 and password == confirm


def _replace_password(user, password):
    # Compare-and-swap: simultaneous requests cannot reuse the same reset link.
    uid, email, previous = user.id, user.email, user.password_hash
    result = db.session.execute(
        update(User).where(User.id == uid, User.password_hash == previous)
        .values(password_hash=generate_password_hash(password))
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        db.session.rollback()
        return False
    db.session.commit()
    reset_login_limit(email)
    return True


def register_password_routes(app, login_required, flash_t, current_lang, email_re):
    @app.route("/forgot-password", methods=["GET", "POST"])
    def forgot_password():
        if request.method == "POST":
            email = request.form.get("email", "").strip().lower()
            if rate_limited("forgot:ip:" + client_ip(), limit=10, window=900):
                flash_t("e_rate")
                return render_template("forgot_password.html"), 429
            # Always show the same message, including for unknown/suspended accounts.
            if len(email) <= 120 and email_re.fullmatch(email):
                key = hashlib.sha256(email.encode("utf-8")).hexdigest()
                if not rate_limited("forgot:account:" + key, limit=3, window=900):
                    user = db.session.scalar(select(User).where(User.email == email))
                    if user and not suspended(user):
                        origin = app.config["PASSWORD_PUBLIC_ORIGIN"]
                        token = issue_token(app.secret_key, user.id, user.password_hash)
                        # Fragment avoids exposing the bearer token in proxy access logs.
                        link = origin + url_for("reset_password") + "#" + token
                        if current_lang() == "so":
                            body = ("Waxaad codsatay in eraygaaga sirta ah dib loo dejiyo.\n"
                                    "Link-kan 15 daqiiqo ayuu shaqaynayaa:\n" + link +
                                    "\n\nHaddii aadan codsan, iska dhaaf farintan.")
                        else:
                            body = ("You requested a password reset. This link expires in 15 minutes:\n"
                                    + link + "\n\nIf you did not request this, ignore this email.")
                        # Release the read transaction before the outbound HTTP request.
                        recipient = user.email
                        db.session.rollback()
                        _send(recipient, "EJAR | Password reset", body)
            flash_t("password_reset_requested", "success")
            return redirect(url_for("forgot_password"))
        return render_template("forgot_password.html")

    @app.route("/reset-password", methods=["GET", "POST"])
    def reset_password():
        token = ""
        if request.method == "POST":
            if rate_limited("reset:ip:" + client_ip(), limit=15, window=900):
                flash_t("e_rate")
                return render_template("reset_password.html", reset_token=""), 429
            token = request.form.get("token", "")
            uid = token_user_id(token)
            user = db.session.get(User, uid) if uid is not None else None
            if not user or suspended(user) or not verify_token(app.secret_key, token, user.id, user.password_hash):
                flash_t("password_invalid_link")
                return render_template("reset_password.html", reset_token=""), 400
            password = request.form.get("password", "")
            if not _new_password_valid(password, request.form.get("confirm_password", "")):
                flash_t("password_requirements")
                return render_template("reset_password.html", reset_token=token), 400
            recipient = user.email
            if not _replace_password(user, password):
                flash_t("password_invalid_link")
                return render_template("reset_password.html", reset_token=""), 400
            lang = current_lang()
            session.clear()
            session["lang"] = lang
            _send(recipient, "EJAR | Password changed", "Your EJAR password was reset. Contact support immediately if this was not you.")
            flash_t("password_reset_done", "success")
            return redirect(url_for("login"))
        return render_template("reset_password.html", reset_token=token)

    @app.route("/change-password", methods=["GET", "POST"])
    @login_required
    def change_password():
        if request.method == "POST":
            if rate_limited("change:account:" + str(g.user.id), limit=5, window=900):
                flash_t("e_rate")
                return render_template("change_password.html"), 429
            old = request.form.get("current_password", "")
            new = request.form.get("password", "")
            if len(old) > 200 or not check_password_hash(g.user.password_hash, old):
                flash_t("password_wrong_current")
            elif not _new_password_valid(new, request.form.get("confirm_password", "")):
                flash_t("password_requirements")
            elif old == new:
                flash_t("password_different")
            else:
                recipient = g.user.email
                if not _replace_password(g.user, new):
                    flash_t("password_invalid_link")
                    return render_template("change_password.html"), 400
                lang = current_lang()
                session.clear()
                session["lang"] = lang
                _send(recipient, "EJAR | Password changed", "Your EJAR password was changed. Contact support immediately if this was not you.")
                flash_t("password_change_done", "success")
                return redirect(url_for("login"))
        return render_template("change_password.html")

    @app.after_request
    def password_no_cache(response):
        if request.endpoint in {"forgot_password", "reset_password", "change_password"}:
            response.headers["Cache-Control"] = "no-store, private"
            response.headers["Referrer-Policy"] = "no-referrer"
            response.headers["X-Robots-Tag"] = "noindex, nofollow"
            if request.endpoint == "reset_password":
                response.headers["Content-Security-Policy"] = (
                    "default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; "
                    "form-action 'self'; base-uri 'none'; frame-ancestors 'none'")
        return response
