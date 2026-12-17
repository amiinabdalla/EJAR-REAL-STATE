"""Server-side security events and durable fixed-window authentication limits."""
import hashlib
import ipaddress
import time
from datetime import datetime, timezone
from flask import g, request, current_app, render_template, jsonify
from sqlalchemy import select, func, text, delete
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from models import db, User
from admin_features import Notice

class SecurityEvent(db.Model):
    __tablename__ = 'ejar_security_events'
    id = db.Column(db.Integer, primary_key=True)
    kind = db.Column(db.String(40), nullable=False)
    severity = db.Column(db.String(10), nullable=False)
    actor_id = db.Column(db.Integer)
    ip = db.Column(db.String(45), nullable=False)
    endpoint = db.Column(db.String(80), nullable=False)
    created_at = db.Column(db.BigInteger, nullable=False, index=True)
    outcome = db.Column(db.String(80), nullable=False)

class AuthLimit(db.Model):
    __tablename__ = 'ejar_auth_limits'
    key = db.Column(db.String(100), primary_key=True)
    started = db.Column(db.BigInteger, nullable=False, index=True)
    count = db.Column(db.Integer, nullable=False)

class AlertThrottle(db.Model):
    __tablename__ = 'ejar_security_throttle'
    key = db.Column(db.String(150), primary_key=True)
    started = db.Column(db.BigInteger, nullable=False, index=True)
    count = db.Column(db.Integer, nullable=False)


def client_ip():
    try: return str(ipaddress.ip_address(request.remote_addr or ''))
    except ValueError: return 'unknown'


def bump(conn, model, key, window, now):
    """Atomic upsert; blocked attempts do not extend the fixed window."""
    t = model.__table__
    insert = pg_insert if conn.dialect.name == 'postgresql' else sqlite_insert
    from sqlalchemy import case
    expired = t.c.started <= now - window
    stmt = insert(t).values(key=key, started=now, count=1)
    stmt = stmt.on_conflict_do_update(index_elements=[t.c.key], set_={
        'started': case((expired, now), else_=t.c.started),
        'count': case((expired, 1), else_=case((t.c.count < 1000000, t.c.count+1), else_=t.c.count))
    }).returning(t.c.count)
    return conn.execute(stmt).scalar_one()


def rate_limited(key, limit=5, window=900):
    now = int(time.time())
    with db.engine.begin() as conn:
        count = bump(conn, AuthLimit, key, window, now)
    return count > limit


def login_account_key(email):
    # Same key for the same normalized email, regardless of proxy/IP.
    digest = hashlib.sha256(email.strip().lower().encode("utf-8")).hexdigest()
    return "login:account:" + digest


def login_limited(email):
    # Separate source and account limits. A higher source ceiling avoids
    # locking all customers behind a shared NAT/proxy after five requests.
    now = int(time.time())
    with db.engine.begin() as conn:
        source_count = bump(conn, AuthLimit, "login:ip:" + client_ip(), 900, now)
        if source_count > 30:
            return True
        return bump(conn, AuthLimit, login_account_key(email), 900, now) > 5


def reset_login_limit(email):
    # Successful authentication clears only the account counter, not IP abuse protection.
    with db.engine.begin() as conn:
        conn.execute(delete(AuthLimit).where(AuthLimit.key == login_account_key(email)))


def record_event(kind, severity, outcome, notify=True):
    # Independent transaction: never commit or roll back the business operation.
    now = int(time.time()); ip = client_ip(); actor = g.get('user')
    endpoint = (request.endpoint or 'unknown')[:80]
    try:
        with db.engine.begin() as conn:
            # Aggregate duplicate events per IP/type/actor for five minutes.
            key = f'{kind}:{ip}:{actor.id if actor else 0}'
            if bump(conn, AlertThrottle, key, 300, now) != 1:
                return
            conn.execute(SecurityEvent.__table__.insert().values(kind=kind, severity=severity,
                actor_id=actor.id if actor else None, ip=ip, endpoint=endpoint,
                created_at=now, outcome=outcome))
            if notify:
                # Global cap: at most ten security notices per five-minute window.
                if bump(conn, AlertThrottle, 'global:notice', 300, now) <= 10:
                    ids = conn.execute(select(User.id).where(User.is_admin == True)).scalars().all()
                    stamp = datetime.fromtimestamp(now, timezone.utc).strftime('%Y-%m-%d %H:%M:%S')
                    for uid in ids:
                        conn.execute(Notice.__table__.insert().values(user_id=uid, kind='security',
                            message=f'Security | {kind.replace("_", " ")} | {outcome}', created_at=stamp))
                    if severity == 'high':
                        g.security_email = f'Security alert: {kind}; {outcome}. Review the EJAR Security Center.'
            # Bounded retention; opportunistic cleanup, no background worker required.
            if bump(conn, AlertThrottle, 'global:cleanup', 3600, now) == 1:
                conn.execute(delete(SecurityEvent).where(SecurityEvent.created_at < now-30*86400))
                conn.execute(delete(AuthLimit).where(AuthLimit.started < now-86400))
                conn.execute(delete(AlertThrottle).where(AlertThrottle.started < now-86400))
    except Exception:
        current_app.logger.exception('Security event could not be recorded')


def register_security(app, admin_required):
    @app.after_request
    def security_monitor(response):
        code = response.status_code
        endpoint = request.endpoint or ''
        if code == 403:
            kind = 'private_document_denied' if endpoint == 'admin_view_doc' else ('admin_access_denied' if request.path.startswith('/admin') else 'permission_denied')
            record_event(kind, 'high', 'Access blocked (403)')
        elif code == 429:
            record_event('rate_limit_exceeded', 'high', 'Temporarily restricted (429)')
        elif code == 413:
            record_event('upload_too_large', 'medium', 'Request rejected (413)')
        elif code == 400 and request.method == 'POST':
            record_event('invalid_request', 'medium', 'Request rejected (400)', notify=False)
        if g.get('security_email'):
            import os, requests
            key, sender, target = (os.getenv(k, '').strip() for k in ('RESEND_API_KEY','EMAIL_FROM','SECURITY_ALERT_EMAIL'))
            if all((key,sender,target)):
                try:
                    requests.post('https://api.resend.com/emails', headers={'Authorization':'Bearer '+key},
                        json={'from':sender,'to':[target],'subject':'EJAR | Security alert','text':g.security_email}, timeout=5).raise_for_status()
                except Exception:
                    current_app.logger.warning('Security email failed; event retained')
        return response

    @app.get('/admin/security')
    @admin_required
    def admin_security():
        return render_template('admin_security.html')

    @app.get('/admin/security/feed')
    @admin_required
    def admin_security_feed():
        since = int(time.time())-86400
        q = select(SecurityEvent).where(SecurityEvent.created_at >= since)
        total = db.session.scalar(select(func.count()).select_from(q.subquery()))
        high = db.session.scalar(select(func.count()).select_from(q.where(SecurityEvent.severity=='high').subquery()))
        rows = db.session.scalars(select(SecurityEvent).order_by(SecurityEvent.id.desc()).limit(100)).all()
        return jsonify(total=total, high=high, items=[dict(id=r.id, kind=r.kind, severity=r.severity, actor_id=r.actor_id, ip=r.ip, endpoint=r.endpoint, outcome=r.outcome, created_at=datetime.fromtimestamp(r.created_at, timezone.utc).isoformat()) for r in rows])
