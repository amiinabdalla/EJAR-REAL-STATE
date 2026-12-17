"""Persistent dashboard events and notification inbox. No browser database keys."""
import os
import requests
from datetime import datetime, timezone
from flask import abort, g, jsonify, request, render_template, current_app, session, redirect, url_for, flash
from sqlalchemy import select, func, update
from models import db, User, Property


def now():
    return datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')


class Activity(db.Model):
    __tablename__ = 'ejar_activity'
    id = db.Column(db.Integer, primary_key=True)
    actor_id = db.Column(db.Integer, nullable=True)
    kind = db.Column(db.String(40), nullable=False)
    message = db.Column(db.Text, nullable=False)
    property_id = db.Column(db.Integer, nullable=True)
    created_at = db.Column(db.String(19), nullable=False, default=now)


class Notice(db.Model):
    __tablename__ = 'ejar_notifications'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    kind = db.Column(db.String(40), nullable=False)
    message = db.Column(db.Text, nullable=False)
    property_id = db.Column(db.Integer, nullable=True)
    created_at = db.Column(db.String(19), nullable=False, default=now)
    read_at = db.Column(db.String(19), nullable=True)


class SuspendedAccount(db.Model):
    __tablename__ = 'ejar_suspended_accounts'
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), primary_key=True)


def suspended(user):
    return bool(user and not user.is_admin and db.session.get(SuspendedAccount, user.id))


def record(kind, message, prop=None, owner=False, admins=True, email=False, actor=None):
    # Called within the same transaction as the business operation.
    actor = actor if actor is not None else g.get('user')
    pid = prop.id if prop else None
    db.session.add(Activity(actor_id=actor.id if actor else None, kind=kind, message=message, property_id=pid))
    recipients = set(db.session.scalars(select(User.id).where(User.is_admin == True)).all()) if admins else set()
    if owner and prop and prop.owner_id:
        recipients.add(prop.owner_id)
    for uid in recipients:
        db.session.add(Notice(user_id=uid, kind=kind, message=message, property_id=pid))
    if email:
        g.ejar_email_queue = g.get('ejar_email_queue', []) + [message]


def send_pending_email():
    messages = g.get('ejar_email_queue', [])
    g.ejar_email_queue = []
    key, sender, target = (os.getenv(k, '').strip() for k in ('RESEND_API_KEY','EMAIL_FROM','SECURITY_ALERT_EMAIL'))
    if not messages or not all((key, sender, target)):
        return
    try:
        response = requests.post('https://api.resend.com/emails',
            headers={'Authorization': 'Bearer ' + key},
            json={'from': sender, 'to': [target], 'subject': 'EJAR | New marketplace activity', 'text': '\n'.join(messages)}, timeout=8)
        response.raise_for_status()
    except Exception:
        current_app.logger.warning('EJAR email delivery failed; in-app notification retained')


def snapshot():
    statuses = dict(db.session.execute(select(Property.status, func.count(Property.id)).group_by(Property.status)).all())
    types = dict(db.session.execute(select(Property.type, func.count(Property.id)).group_by(Property.type)).all())
    cities = db.session.execute(select(Property.city, func.count(Property.id)).group_by(Property.city).order_by(func.count(Property.id).desc()).limit(12)).all()
    return dict(total=sum(statuses.values()), statuses=statuses, types=types, cities=[list(x) for x in cities],
                verified=db.session.scalar(select(func.count(Property.id)).where(Property.is_verified == True)),
                users=db.session.scalar(select(func.count(User.id))),
                documents=db.session.scalar(select(func.count(Property.id)).where(Property.ownership_doc.is_not(None))))


def inbox():
    q = select(Notice).where(Notice.user_id == g.user.id)
    rows = db.session.scalars(q.order_by(Notice.id.desc()).limit(50)).all()
    unread = db.session.scalar(select(func.count(Notice.id)).where(Notice.user_id == g.user.id, Notice.read_at.is_(None)))
    return dict(unread=unread, items=[dict(id=n.id, kind=n.kind, message=n.message, property_id=n.property_id, created_at=n.created_at, read=bool(n.read_at)) for n in rows])


def activity_rows():
    return db.session.scalars(select(Activity).order_by(Activity.id.desc()).limit(100)).all()


def register_routes(app, admin_required, login_required):
    @app.after_request
    def dashboard_no_cache(response):
        if request.path.startswith(('/admin', '/notifications')):
            response.headers['Cache-Control'] = 'private, no-store'
        return response

    @app.get('/notifications/feed')
    @login_required
    def notification_feed():
        return jsonify(inbox())

    @app.post('/notifications/read')
    @login_required
    def notification_read():
        db.session.execute(update(Notice).where(Notice.user_id == g.user.id, Notice.read_at.is_(None)).values(read_at=now()))
        db.session.commit()
        return jsonify(ok=True)

    @app.get('/admin/live')
    @admin_required
    def admin_live():
        return jsonify(snapshot())

    @app.get('/admin/users')
    @admin_required
    def admin_users():
        users = db.session.scalars(select(User).order_by(User.id.desc()).limit(200)).all()
        blocked = set(db.session.scalars(select(SuspendedAccount.user_id)).all())
        return render_template('admin_users.html', users=users, blocked=blocked)

    @app.post('/admin/users/<int:uid>/status')
    @admin_required
    def admin_user_status(uid):
        user = db.session.get(User, uid)
        if not user: abort(404)
        if user.is_admin or uid == g.user.id: abort(403)
        action = request.form.get('action')
        existing = db.session.get(SuspendedAccount, uid)
        if action == 'suspend' and not existing:
            db.session.add(SuspendedAccount(user_id=uid))
        elif action == 'restore' and existing:
            db.session.delete(existing)
        else: abort(400)
        record('account_' + action, f'Account #{uid}: {action}', admins=False)
        db.session.commit()
        return redirect(url_for('admin_users'))

    @app.get('/admin/activity')
    @admin_required
    def admin_activity():
        return render_template('admin_activity.html', activities=activity_rows())

    @app.get('/admin/documents')
    @admin_required
    def admin_documents():
        props = db.session.scalars(select(Property).where(Property.ownership_doc.is_not(None)).order_by(Property.id.desc()).limit(200)).all()
        return render_template('admin_documents.html', props=props)
