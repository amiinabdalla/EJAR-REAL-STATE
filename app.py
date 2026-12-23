"""
EJAR - Real Estate & Land Marketplace (Flask + SQLAlchemy)

Local:   python app.py                 -> http://127.0.0.1:5000
Render:  gunicorn app:app --workers 1 --threads 4   (see render.yaml)

Storage modes (chosen automatically from environment variables):
  DATABASE_URL    set -> PostgreSQL (production)   | not set -> SQLite file (local)
  CLOUDINARY_URL  set -> photos on Cloudinary      | not set -> photos in ./uploads

Models live in models.py:  User, Property, Image (one-to-many), Favorite.
"""
import io
import math
import os
import re
import secrets
import sqlite3
import time
import uuid
import requests
from functools import wraps
from markupsafe import Markup, escape

from flask import (Flask, Response, abort, flash, g, jsonify, redirect,
                   render_template, request, send_from_directory, session,
                   url_for)
from PIL import Image as PILImage
from PIL import ImageOps
from sqlalchemy import case, event, func, inspect, or_, select, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from i18n import JS_KEYS, LANGS, tr
from models import Favorite, Image, Property, User, db
from admin_features import record, suspended, send_pending_email, snapshot, activity_rows, register_routes
from security import (rate_limited, record_event, register_security, client_ip,
                      login_limited, reset_login_limit)
from password_features import register_password_routes, set_session_identity, valid_session_identity
from password_tokens import trusted_origin
from search_v8 import validate_numbers, search_return_url
from property_v6 import (FORM_FIELDS, parse_details, migration_statements, applicable, location_changed)

# --------------------------------------------------------------------------
# Configuration (everything sensitive comes from environment variables)
# --------------------------------------------------------------------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
IS_PROD = bool(os.environ.get("RENDER"))          # Render sets RENDER=true

DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
USE_PG = bool(DATABASE_URL)
SUPABASE_URL = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
SUPABASE_SECRET_KEY = os.environ.get("SUPABASE_SECRET_KEY", "").strip()
USE_SUPABASE = bool(SUPABASE_URL and SUPABASE_SECRET_KEY)
if bool(SUPABASE_URL) != bool(SUPABASE_SECRET_KEY):
    raise RuntimeError("Configure both SUPABASE_URL and SUPABASE_SECRET_KEY")
if USE_SUPABASE and not re.fullmatch(r"https://[a-z0-9]+\.supabase\.co", SUPABASE_URL):
    raise RuntimeError("SUPABASE_URL must be the HTTPS project URL")
if IS_PROD and not USE_SUPABASE:
    raise RuntimeError("Supabase Storage configuration required on Render")
USE_CLOUD = not USE_SUPABASE and bool(os.environ.get("CLOUDINARY_URL", "").strip())
MAX_FILE_BYTES = 5 * 1024 * 1024
PHOTO_BUCKET = "property-images"
DOC_BUCKET = "ownership-documents"
DOC_PREFIX = "supabase:"


if USE_CLOUD:
    import cloudinary
    import cloudinary.uploader
    cloudinary.config(secure=True)      # credentials are read from CLOUDINARY_URL

# DATA_DIR is only used in local mode (SQLite file + ./uploads folder).
DATA_DIR = os.environ.get("DATA_DIR", BASE_DIR)
DB_PATH = os.path.join(DATA_DIR, "bosaso_realestate.db")
UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")
PRIVATE_DOC_DIR = os.path.join(DATA_DIR, "private_docs")
os.makedirs(PRIVATE_DOC_DIR, exist_ok=True)
ALLOWED_DOC_EXT = {"pdf", "jpg", "jpeg", "png"}
os.makedirs(UPLOAD_DIR, exist_ok=True)

BRAND_NAME = os.environ.get("BRAND_NAME", "EJAR")
# Optional: official Google Maps layers (needs a billing-enabled key, see README)
GOOGLE_MAPS_KEY = os.environ.get("GOOGLE_MAPS_API_KEY", "").strip()
# Optional: Google "Maps Embed API" key for the Google Maps tab on listing pages.
# The Embed API is free with no usage cap, but Google still requires a key from a
# billing-enabled Cloud project. Restrict the key to the Maps Embed API + your domain.
GOOGLE_EMBED_KEY = os.environ.get("GOOGLE_EMBED_API_KEY", "").strip()
ADMIN_WHATSAPP = re.sub(r"\D", "", os.environ.get("ADMIN_WHATSAPP", "252904661683"))


def _database_uri():
    url = DATABASE_URL
    if not url:
        return "sqlite:///" + DB_PATH
    # Render / Heroku style URLs -> SQLAlchemy + psycopg 3
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


app = Flask(__name__)
if IS_PROD and not os.environ.get("SECRET_KEY", "").strip():
    raise RuntimeError("SECRET_KEY required on Render")
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
app.config["PASSWORD_PUBLIC_ORIGIN"] = trusted_origin(
    os.environ.get("PUBLIC_BASE_URL") or os.environ.get("RENDER_EXTERNAL_URL") or
    ("https://ejar-real-state.onrender.com" if IS_PROD else "http://127.0.0.1:5000"), IS_PROD)
app.config.update(
    MAX_CONTENT_LENGTH=24 * 1024 * 1024,           # max request size (24 MB)
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=IS_PROD,
    PERMANENT_SESSION_LIFETIME=60 * 60 * 24 * 30,  # 30 days
    SQLALCHEMY_DATABASE_URI=_database_uri(),
    SQLALCHEMY_ENGINE_OPTIONS={"pool_pre_ping": True, "pool_recycle": 280},
    SQLALCHEMY_TRACK_MODIFICATIONS=False,
)
# Render terminates HTTPS in front of us; trust its forwarded headers.
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
db.init_app(app)


@event.listens_for(Engine, "connect")
def _sqlite_foreign_keys(dbapi_conn, _record):
    if isinstance(dbapi_conn, sqlite3.Connection):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()


PUNTLAND_CENTER = (8.9, 48.9)
PUNTLAND_ZOOM = 7
# Sanity box so a pin can never land on the other side of the world.
LAT_RANGE = (6.0, 12.2)
LNG_RANGE = (46.5, 51.5)

# Cities / towns with approximate centres (lat, lng). To add a town, add one line:
# the filters, the add-listing form and the map pick it up automatically.
CITIES = {
    "Bosaso": (11.2842, 49.1816),
    "Garowe": (8.4054, 48.4845),
    "Galkayo": (6.7697, 47.4308),
    "Qardho": (9.5000, 49.0833),
    "Burtinle": (8.1667, 48.2833),
    "Eyl": (7.9803, 49.8164),
    "Iskushuban": (10.2833, 50.2333),
    "Bandarbeyla": (9.4833, 50.8000),
    "Caluula": (11.9667, 50.7500),
    "Other": None,            # any pin inside the Puntland box above
}
MAX_CITY_DISTANCE_KM = 100    # a pin must be within this distance of its city centre

# Neighbourhood suggestions (free text is always allowed). Add other cities when known.
NEIGHBORHOODS_BY_CITY = {
    "Bosaso": ["Bander Ziada", "Baalade", "Suweyto", "Horseed", "Shabelle",
               "Waaberi", "Galkacyo Road"],
}

TYPES = ("Rent", "Sale")                                   # filter name: status
CATEGORIES = ("House", "Apartment", "Land", "Commercial")  # filter: property_type
MAX_IMAGES = 6
ALLOWED_EXT = {"jpg", "jpeg", "png", "webp"}
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# NOTE: coordinates are approximate and the WhatsApp numbers are fake placeholders.
SAMPLE_PROPERTIES = [
    {
        "title": "Modern 4-Bedroom Villa in Bander Ziada",
        "description": "Spacious villa with a walled compound, 3 bathrooms, "
                       "generator room and water tank. Quiet street, close to "
                       "the main road and the port.",
        "price": 185000, "type": "Sale", "category": "House",
        "neighborhood": "Bander Ziada", "latitude": 11.2905, "longitude": 49.1960,
        "whatsapp_number": "252907000001", "is_verified": True,
        "images": ["https://images.unsplash.com/photo-1564013799919-ab600027ffc6?w=800"],
    },
    {
        "title": "3-Bedroom House for Rent in Baalade",
        "description": "Clean family house with tiled floors, kitchen, "
                       "2 bathrooms and a small yard. Available immediately.",
        "price": 350, "type": "Rent", "category": "House",
        "neighborhood": "Baalade", "latitude": 11.2788, "longitude": 49.1792,
        "whatsapp_number": "252907000002", "is_verified": True,
        "images": ["https://images.unsplash.com/photo-1568605114967-8130f3a36994?w=800"],
    },
    {
        "title": "600 m² Residential Land in Suweyto",
        "description": "Flat, ready-to-build plot with clear ownership "
                       "documents. Close to the main road. Ideal for a family "
                       "home or small apartment block.",
        "price": 42000, "type": "Sale", "category": "Land",
        "neighborhood": "Suweyto", "latitude": 11.2660, "longitude": 49.1715,
        "whatsapp_number": "252907000003", "is_verified": False,
        "images": ["https://images.unsplash.com/photo-1500382017468-9049fed747ef?w=800"],
    },
    {
        "title": "2-Bedroom Apartment near the Port",
        "description": "Second-floor apartment with sea breeze, balcony, "
                       "reliable water supply and secure entrance. "
                       "Perfect for small families or professionals.",
        "price": 280, "type": "Rent", "category": "Apartment",
        "neighborhood": "Bander Ziada", "latitude": 11.2872, "longitude": 49.1858,
        "whatsapp_number": "252907000004", "is_verified": True,
        "images": ["https://images.unsplash.com/photo-1545324418-cc1a3fa10c00?w=800"],
    },
    {
        "title": "Family House for Rent in Garowe",
        "description": "Bright 3-bedroom house in a quiet area of Garowe with a "
                       "walled yard, water tank and parking space.",
        "city": "Garowe", "neighborhood": "Central Garowe",
        "price": 400, "type": "Rent", "category": "House",
        "latitude": 8.4062, "longitude": 48.4831,
        "whatsapp_number": "252907000005", "is_verified": False,
        "images": ["https://images.unsplash.com/photo-1570129477492-45c003edd2be?w=800"],
    },
    {
        "title": "Shop Space on the Main Road in Galkayo",
        "description": "Ground-floor commercial space with a wide frontage on a "
                       "busy road. Suitable for a shop, pharmacy or office.",
        "city": "Galkayo", "neighborhood": "Central Galkayo",
        "price": 650, "type": "Rent", "category": "Commercial",
        "latitude": 6.7712, "longitude": 47.4296,
        "whatsapp_number": "252907000006", "is_verified": False,
        "images": ["https://images.unsplash.com/photo-1604719312566-8912e9227c6a?w=800"],
    },
]


# --------------------------------------------------------------------------
# Database bootstrap
# --------------------------------------------------------------------------
def _prepare_sqlite_file():
    """Old local SQLite files carry CHECK constraints that reject the new
    'Commercial' category. Keep such a file as a backup and start a fresh one."""
    if USE_PG or not os.path.exists(DB_PATH):
        return
    con = sqlite3.connect(DB_PATH)
    try:
        row = con.execute("SELECT sql FROM sqlite_master "
                          "WHERE type='table' AND name='properties'").fetchone()
    finally:
        con.close()
    if row and row[0] and "CHECK" in row[0] and "Commercial" not in row[0]:
        backup = DB_PATH[:-3] + f".old-{int(time.time())}.db"
        os.replace(DB_PATH, backup)
        print(f"[info] Old local database backed up to {os.path.basename(backup)}; "
              "starting a fresh one.")


def _relax_postgres_checks():
    """Existing PostgreSQL tables (first versions) only allowed 3 categories."""
    if not USE_PG:
        return
    try:
        db.session.execute(text(
            "ALTER TABLE properties DROP CONSTRAINT IF EXISTS properties_category_check"))
        db.session.commit()
    except Exception as exc:          # not fatal (e.g. table has no such constraint)
        db.session.rollback()
        print("[warn] could not relax category constraint:", exc)

def _ensure_columns():
    """Add columns introduced after the first release (existing rows -> Bosaso)."""
    cols = {c["name"] for c in inspect(db.engine).get_columns("properties")}
    if "city" not in cols:
        db.session.execute(text(
            "ALTER TABLE properties ADD COLUMN city VARCHAR(40) NOT NULL DEFAULT 'Bosaso'"))
        db.session.commit()
        print("[info] Added 'city' column: existing listings were set to Bosaso.")
    if "reject_reason" not in cols:
        db.session.execute(text(
            "ALTER TABLE properties ADD COLUMN reject_reason TEXT"))
        db.session.commit()
        print("[info] Added 'reject_reason' column.")
    # V6 migration: additive only, no changes to existing listing values.
    cols = {c["name"] for c in inspect(db.engine).get_columns("properties")}
    with db.engine.begin() as conn:
        for statement in migration_statements(cols, postgres=USE_PG):
            conn.execute(text(statement))



def _ensure_admin():
    email = os.environ.get("ADMIN_EMAIL", "").strip().lower()
    password = os.environ.get("ADMIN_PASSWORD", "")
    if not IS_PROD and not password:      # local development convenience only
        email = email or "admin@bosaso.local"
        password = "admin123"
        print("[dev] Admin login -> admin@bosaso.local / admin123")
    if not email or not password:
        print("[warn] ADMIN_EMAIL / ADMIN_PASSWORD not set: no admin account created.")
        return
    user = db.session.scalar(select(User).where(User.email == email))
    try:
        if user is None:
            db.session.add(User(name="Admin", email=email, is_admin=True,
                                password_hash=generate_password_hash(password)))
        else:
            user.is_admin = True
            # Existing password is authoritative; do not undo password changes on restart.
        db.session.commit()
    except IntegrityError:
        db.session.rollback()


def _seed_samples():
    if os.environ.get("SEED_SAMPLES", "0") == "0":
        return
    if db.session.scalar(select(func.count(Property.id))):
        return
    for p in SAMPLE_PROPERTIES:
        prop = Property(
            title=p["title"], description=p["description"], price=p["price"],
            type=p["type"], category=p["category"], neighborhood=p["neighborhood"],
            city=p.get("city", "Bosaso"), latitude=p["latitude"], longitude=p["longitude"],
            whatsapp_number=p["whatsapp_number"], is_verified=p["is_verified"],
            status="approved")
        prop.images = [Image(image_url=u) for u in p["images"]]
        db.session.add(prop)
    db.session.commit()
    print(f"Seeded {len(SAMPLE_PROPERTIES)} sample properties.")


def init_db():
    _prepare_sqlite_file()
    with app.app_context():
        db.create_all()          # creates missing tables only (e.g. favorites)
        if USE_PG:
            for table in ("ejar_activity", "ejar_notifications", "ejar_suspended_accounts", "ejar_security_events", "ejar_auth_limits", "ejar_security_throttle"):
                db.session.execute(text(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY"))
            db.session.commit()
        _ensure_columns()
        _relax_postgres_checks()
        _ensure_admin()
        _seed_samples()
    print("Database:", "PostgreSQL" if USE_PG else "SQLite",
          "| Photos:", "Supabase" if USE_SUPABASE else ("Cloudinary" if USE_CLOUD else "local disk"))


# --------------------------------------------------------------------------
# Language, CSRF, auth helpers
# --------------------------------------------------------------------------
def current_lang():
    lang = session.get("lang")
    if lang in LANGS:
        return lang
    return request.accept_languages.best_match(list(LANGS)) or "en"


def flash_t(key, category="error", **kw):
    flash(tr(current_lang(), key, **kw), category)


def csrf_token():
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_urlsafe(32)
    return session["_csrf"]


app.jinja_env.globals["csrf_token"] = csrf_token


@app.template_filter("rejection_message")
def rejection_message(value):
    # Support simple pasted Markdown without allowing user-supplied HTML.
    value = (value or "").replace("\r\n", "\n").replace("\r", "\n")
    value = re.sub(r"(?m)^[ \t]*(?:>[ \t]*)+", "", value)
    parts = re.split(r"(\*\*[^*\n]+\*\*)", value)
    return Markup("").join(
        Markup("<strong>{}</strong>").format(part[2:-2])
        if part.startswith("**") and part.endswith("**") and len(part) > 4
        else escape(part) for part in parts
    )


def seo_url(endpoint, **values):
    """Canonical public URL from the configured origin, not request Host."""
    return app.config["PASSWORD_PUBLIC_ORIGIN"] + url_for(endpoint, **values)


@app.context_processor
def inject_globals():
    lang = current_lang()
    return dict(
        t=lambda key, **kw: tr(lang, key, **kw),
        lang=lang,
        seo_url=seo_url,
        brand=BRAND_NAME,
        current_user=g.get("user"),
        js_t={k: tr(lang, k) for k in JS_KEYS},
        admin_whatsapp=ADMIN_WHATSAPP,
        cities=list(CITIES),
        city_centers={name: c for name, c in CITIES.items() if c},
        areas_by_city=NEIGHBORHOODS_BY_CITY,
        property_applicable=applicable,
        puntland_center=PUNTLAND_CENTER,
        puntland_zoom=PUNTLAND_ZOOM,
        google_maps_key=GOOGLE_MAPS_KEY,
        google_embed_key=GOOGLE_EMBED_KEY,
        map_cfg={
            "google": bool(GOOGLE_MAPS_KEY),
            "labels": {
                "osm": tr(lang, "map_osm"), "hybrid": tr(lang, "map_hybrid"),
                "satellite": tr(lang, "map_satellite"), "google": tr(lang, "map_google"),
                "google_hybrid": tr(lang, "map_google_hybrid"),
            },
        },
    )


@app.before_request
def load_user_and_check_csrf():
    g.user = None
    if request.endpoint in (None, "static", "uploads", "favicon_ico"):
        return
    uid = session.get("user_id")
    if uid:
        g.user = db.session.get(User, uid)
        if g.user is None or suspended(g.user) or not valid_session_identity(g.user):
            session.pop("user_id", None)
            session.pop("auth_stamp", None)
            g.user = None
    if request.method == "POST":
        token = session.get("_csrf", "")
        sent = request.form.get("_csrf") or request.headers.get("X-CSRF-Token", "")
        if not token or not secrets.compare_digest(token, sent):
            abort(400)


@app.after_request
def security_headers(resp):
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return resp


def login_required(view):
    @wraps(view)
    def wrapper(*a, **kw):
        if g.user is None:
            flash_t("flash_need_login", "error")
            return redirect(url_for("login", next=request.path))
        return view(*a, **kw)
    return wrapper


def admin_required(view):
    @wraps(view)
    def wrapper(*a, **kw):
        if g.user is None:
            return redirect(url_for("login", next=request.path))
        if not g.user.is_admin:
            abort(403)
        return view(*a, **kw)
    return wrapper


def safe_next(target, default=None):
    if target and target.startswith("/") and not target.startswith("//"):
        return target
    return default or url_for("dashboard")


# --------------------------------------------------------------------------
# Property helpers
# --------------------------------------------------------------------------
def clean_whatsapp(raw):
    digits = re.sub(r"\D", "", raw or "")
    if digits.startswith("00"):
        digits = digits[2:]
    return digits


def favorite_ids_for(user):
    if user is None:
        return set()
    return set(db.session.scalars(
        select(Favorite.property_id).where(Favorite.user_id == user.id)))


def _like(value):
    escaped = value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def build_property_query(args, only_approved=True):
    """Search & filter. Supported query parameters:

        city           Bosaso | Garowe | Galkayo | ...  (see CITIES)
        location       neighborhood (partial, case-insensitive)   [old: neighborhood]
        property_type  House | Apartment | Land | Commercial       [old: category]
        status         Rent | Sale                                 [old: type]
        min_price, max_price
        q              free text (title / description / neighborhood)
    """
    query = select(Property).options(selectinload(Property.images))
    if only_approved:
        query = query.where(Property.status == "approved")

    rent_sale = (args.get("status") or args.get("type") or "").strip()
    if rent_sale in TYPES:
        query = query.where(Property.type == rent_sale)

    category = (args.get("property_type") or args.get("category") or "").strip()
    if category in CATEGORIES:
        query = query.where(Property.category == category)

    city = (args.get("city") or "").strip()
    if city in CITIES:
        query = query.where(Property.city == city)

    location = (args.get("location") or args.get("neighborhood") or "").strip()
    if location:
        query = query.where(Property.neighborhood.ilike(_like(location), escape="\\"))

    numbers = validate_numbers(args)
    low, high = numbers["min_price"], numbers["max_price"]
    if low is not None:
        query = query.where(Property.price >= low)
    if high is not None:
        query = query.where(Property.price <= high)

    bedrooms = numbers["min_bedrooms"]
    if bedrooms is not None:
        # Unknown bedroom counts are not confirmed matches. Never infer from titles.
        query = query.where(Property.bedrooms.is_not(None), Property.bedrooms >= bedrooms)
    min_size = numbers["min_size"]
    if min_size is not None and min_size > 0:
        query = query.where(Property.size_m2 >= min_size)
    furnishing = args.get("furnishing")
    if furnishing in ("furnished", "unfurnished", "semi_furnished"):
        query = query.where(Property.furnishing == furnishing)
    availability = args.get("availability")
    if availability in ("available", "from_date", "occupied"):
        query = query.where(Property.availability == availability)
    if args.get("verified_location") == "1":
        query = query.where(Property.location_verified_at.is_not(None))

    term = (args.get("q") or "").strip()
    if term:
        pattern = _like(term[:100])
        query = query.where(or_(
            Property.title.ilike(pattern, escape="\\"),
            Property.description.ilike(pattern, escape="\\"),
            Property.neighborhood.ilike(pattern, escape="\\"),
            Property.city.ilike(pattern, escape="\\"),
            Property.street_name.ilike(pattern, escape="\\"),
            Property.nearby_landmarks.ilike(pattern, escape="\\")))

    return query.order_by(Property.is_verified.desc(), Property.created_at.desc(),
                          Property.id.desc())


def get_property_or_404(pid):
    prop = db.session.get(Property, pid)
    if prop is None:
        abort(404)
    return prop


def can_manage(prop):
    return g.user is not None and (g.user.is_admin or prop.owner_id == g.user.id)


class ImageError(Exception):
    def __init__(self, key):
        super().__init__(key)
        self.key = key


def _storage_request(method, path, **kwargs):
    # The modern sb_secret key is sent as apikey, not as a JWT.
    headers = {"apikey": SUPABASE_SECRET_KEY}
    headers.update(kwargs.pop("headers", {}))
    response = requests.request(method, SUPABASE_URL + "/storage/v1/" + path,
                                headers=headers, timeout=(5, 25),
                                allow_redirects=False, **kwargs)
    if not 200 <= response.status_code < 300:
        raise RuntimeError(f"Storage request failed ({response.status_code})")
    return response


def _storage_upload(bucket, name, data, mime):
    _storage_request("POST", f"object/{bucket}/{name}", data=data,
                     headers={"Content-Type": mime, "x-upsert": "false"})


def _storage_delete(bucket, name):
    if not USE_SUPABASE or not re.fullmatch(r"[a-f0-9]{32}\.(jpg|jpeg|png|pdf)", name):
        return
    try:
        _storage_request("DELETE", f"object/{bucket}", json={"prefixes": [name]})
    except Exception:
        app.logger.warning("Supabase object deletion failed; manual cleanup may be needed")


def _store_image(jpeg_bytes):
    """Save one processed photo and return its public URL."""
    if USE_SUPABASE:
        name = uuid.uuid4().hex + ".jpg"
        _storage_upload(PHOTO_BUCKET, name, jpeg_bytes, "image/jpeg")
        return f"{SUPABASE_URL}/storage/v1/object/public/{PHOTO_BUCKET}/{name}"
    if USE_CLOUD:
        res = cloudinary.uploader.upload(io.BytesIO(jpeg_bytes), folder="bosaso-homes",
                                         resource_type="image")
        return res["secure_url"]
    name = uuid.uuid4().hex + ".jpg"
    with open(os.path.join(UPLOAD_DIR, name), "wb") as fh:
        fh.write(jpeg_bytes)
    return "/uploads/" + name


def save_images(files):
    """Validate, resize and store uploads. Returns list of image URLs."""
    saved = []
    try:
        for f in files:
            ext = f.filename.rsplit(".", 1)[-1].lower() if "." in f.filename else ""
            if ext not in ALLOWED_EXT:
                raise ImageError("e_images_type")
            try:
                raw = f.stream.read(MAX_FILE_BYTES + 1)
                if len(raw) > MAX_FILE_BYTES:
                    raise ImageError("e_images_bad")
                img = PILImage.open(io.BytesIO(raw))
                if img.format not in {"JPEG", "PNG", "WEBP"} or img.width * img.height > 25_000_000:
                    raise ImageError("e_images_bad")
                img = ImageOps.exif_transpose(img).convert("RGB")
            except Exception:
                raise ImageError("e_images_bad")
            img.thumbnail((1400, 1400))
            buf = io.BytesIO()
            img.save(buf, "JPEG", quality=82, optimize=True)
            try:
                saved.append(_store_image(buf.getvalue()))
            except Exception as exc:
                app.logger.error("Photo storage failed: %s", exc)
                raise ImageError("e_images_upload")
    except ImageError:
        for url in saved:
            remove_upload(url)
        raise
    return saved


def remove_upload(url):
    """Delete a stored photo (local file or Cloudinary asset). Never raises."""
    if not url:
        return
    prefix = f"{SUPABASE_URL}/storage/v1/object/public/{PHOTO_BUCKET}/"
    if USE_SUPABASE and url.startswith(prefix):
        _storage_delete(PHOTO_BUCKET, url[len(prefix):])
    elif url.startswith("/uploads/"):
        try:
            os.remove(os.path.join(UPLOAD_DIR, os.path.basename(url)))
        except OSError:
            pass
    elif USE_CLOUD and "res.cloudinary.com" in url:
        m = re.search(r"/upload/(?:v\d+/)?(.+?)\.[A-Za-z0-9]+$", url)
        if m:
            try:
                cloudinary.uploader.destroy(m.group(1), resource_type="image")
            except Exception as exc:
                app.logger.warning("Cloudinary delete failed: %s", exc)


def save_ownership_doc(file_storage):
    """Save private ownership document (PDF or image). Returns stored filename/URL."""
    if not file_storage or not file_storage.filename:
        return None
    ext = file_storage.filename.rsplit(".", 1)[-1].lower() if "." in file_storage.filename else ""
    if ext not in ALLOWED_DOC_EXT:
        raise ImageError("e_doc_type")
    raw = file_storage.stream.read(MAX_FILE_BYTES + 1)
    if not raw or len(raw) > MAX_FILE_BYTES:
        raise ImageError("e_doc_type")
    mime = {"pdf": "application/pdf", "jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png"}[ext]
    if ext == "pdf":
        if not raw.startswith(b"%PDF-") or b"%%EOF" not in raw[-2048:]:
            raise ImageError("e_doc_type")
    else:
        try:
            with PILImage.open(io.BytesIO(raw)) as img:
                if img.format != ("PNG" if ext == "png" else "JPEG") or img.width * img.height > 25_000_000:
                    raise ValueError("Invalid image")
                img.verify()
        except Exception:
            raise ImageError("e_doc_type")
    safe_name = f"{uuid.uuid4().hex}.{ext}"
    try:
        if USE_SUPABASE:
            _storage_upload(DOC_BUCKET, safe_name, raw, mime)
            return DOC_PREFIX + safe_name
        with open(os.path.join(PRIVATE_DOC_DIR, safe_name), "wb") as fh:
            fh.write(raw)
        return safe_name
    except Exception:
        app.logger.warning("Ownership document upload failed")
        raise ImageError("e_images_upload")


def remove_ownership_doc(doc_ref):
    if not doc_ref:
        return
    if doc_ref.startswith(DOC_PREFIX):
        _storage_delete(DOC_BUCKET, doc_ref[len(DOC_PREFIX):])
    elif not doc_ref.startswith("http"):
        try:
            os.remove(os.path.join(PRIVATE_DOC_DIR, os.path.basename(doc_ref)))
        except OSError:
            pass


def commit_or_cleanup(new_urls=(), new_doc=None):
    """Commit; if it fails, roll back and delete photos we just stored."""
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        for url in new_urls:
            remove_upload(url)
        remove_ownership_doc(new_doc)
        raise


_PLUS_ALPHABET = "23456789CFGHJMPQRVWX"


def plus_code(lat, lng):
    """10-digit Plus Code (Open Location Code), e.g. '849VCWC8+R9' (~14 m cell).

    Google's Maps Embed API 'place' mode accepts a plus code (not raw lat/lng)
    as the marker location, so we convert the listing's coordinates."""
    lat_i = min(max(int((lat + 90) * 8000), 0), 180 * 8000 - 1)
    lng_i = int(((lng + 180) % 360) * 8000)
    chars = []
    for power in (20 ** 4, 20 ** 3, 20 ** 2, 20, 1):
        chars.append(_PLUS_ALPHABET[(lat_i // power) % 20])
        chars.append(_PLUS_ALPHABET[(lng_i // power) % 20])
    code = "".join(chars)
    return code[:8] + "+" + code[8:]


def _distance_km(lat1, lng1, lat2, lng2):
    """Great-circle distance (haversine)."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi, dlmb = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def parse_property_form(form, is_admin):
    errors, data = [], {}

    owner_name = form.get("owner_name", "").strip()
    if not owner_name or len(owner_name) > 120:
        errors.append("e_owner_name")
    data["owner_name"] = owner_name

    owner_role = form.get("owner_role", "Owner").strip()
    if owner_role not in ("Owner", "Agent", "Broker", "Family"):
        owner_role = "Owner"
    data["owner_role"] = owner_role

    title = form.get("title", "").strip()
    if not title or len(title) > 120:
        errors.append("e_title")
    data["title"] = title

    desc = form.get("description", "").strip()
    if len(desc) > 2000:
        errors.append("e_desc_long")
    data["description"] = desc

    try:
        price = float(form.get("price", ""))
        if not 0 < price < 1e10:
            raise ValueError
    except ValueError:
        errors.append("e_price")
        price = None
    data["price"] = price

    if form.get("type") not in TYPES:
        errors.append("e_type")
    data["type"] = form.get("type")
    if form.get("category") not in CATEGORIES:
        errors.append("e_category")
    data["category"] = form.get("category")

    city = form.get("city", "").strip()
    if city not in CITIES:
        errors.append("e_city")
    data["city"] = city

    area = form.get("neighborhood", "").strip()
    if not area or len(area) > 60:
        errors.append("e_area")
    data["neighborhood"] = area

    try:
        lat, lng = float(form.get("latitude", "")), float(form.get("longitude", ""))
        if not (LAT_RANGE[0] <= lat <= LAT_RANGE[1] and LNG_RANGE[0] <= lng <= LNG_RANGE[1]):
            raise ValueError
    except ValueError:
        errors.append("e_coords")
        lat = lng = None
    else:
        centre = CITIES.get(city)
        if centre and _distance_km(lat, lng, *centre) > MAX_CITY_DISTANCE_KM:
            errors.append("e_coords_city")
    data["latitude"], data["longitude"] = lat, lng

    wa = clean_whatsapp(form.get("whatsapp_number"))
    if not 8 <= len(wa) <= 15 or wa.startswith("0"):
        errors.append("e_whatsapp")
    data["whatsapp_number"] = wa

    details, invalid_fields = parse_details(form, data["category"], data["type"])
    data.update(details)
    if invalid_fields:
        errors.append("e_property_details")
    data["is_verified"] = bool(is_admin and form.get("is_verified"))
    return data, errors


def _form_values(prop):
    price = prop.price
    return {
        "owner_name": prop.owner_name or "",
        "owner_role": prop.owner_role or "Owner",
        "title": prop.title, "description": prop.description or "",
        "price": int(price) if price == int(price) else price,
        "type": prop.type, "category": prop.category, "city": prop.city,
        "neighborhood": prop.neighborhood, "latitude": prop.latitude,
        "longitude": prop.longitude, "whatsapp_number": prop.whatsapp_number,
        "is_verified": "1" if prop.is_verified else "",
        **{field: getattr(prop, field) if getattr(prop, field) is not None else "" for field in FORM_FIELDS},
    }


def _apply_form(prop, data):
    if location_changed(prop, data):
        prop.location_verified_at = None
    for field in ("title", "description", "price", "type", "category", "city",
                  "neighborhood", "latitude", "longitude", "whatsapp_number",
                  "owner_name", "owner_role", *FORM_FIELDS):
        setattr(prop, field, data[field])


# --------------------------------------------------------------------------
# Public pages + API
# --------------------------------------------------------------------------
@app.route('/terms')
def terms():
    return render_template('terms.html', seo_canonical=seo_url('terms'))

@app.route('/privacy')
def privacy():
    return render_template('privacy.html', seo_canonical=seo_url('privacy'))


@app.route("/")
def index():
    return render_template("index.html", seo_canonical=seo_url("index"))


@app.route("/api/properties")
def api_properties():
    try:
        query = build_property_query(request.args)
    except ValueError:
        return jsonify(error=tr(current_lang(), "invalid_search")), 400
    props = db.session.scalars(query).all()
    fav_ids = favorite_ids_for(g.user)
    return jsonify([p.to_dict(fav_ids) for p in props])      # public: no owner data


@app.route("/property/<int:pid>")
def property_detail(pid):
    prop = get_property_or_404(pid)
    manageable = can_manage(prop)
    if prop.status != "approved" and not manageable:
        abort(404)
    return render_template("property.html",
                           p=prop.to_dict(favorite_ids_for(g.user)),
                           seo_canonical=seo_url("property_detail", pid=pid) if prop.status == "approved" else None,
                           search_return=search_return_url(request.args.get("return_to")),
                           owner_name=prop.owner_name,
                           manageable=manageable,
                           plus_code=plus_code(prop.latitude, prop.longitude))


@app.route("/lang/<code>")
def set_lang(code):
    if code in LANGS:
        session["lang"] = code
    ref = request.referrer or ""
    if ref.startswith(request.host_url):
        return redirect(ref)
    return redirect(url_for("index"))


@app.route("/uploads/<path:filename>")
def uploads(filename):
    return send_from_directory(UPLOAD_DIR, filename, max_age=60 * 60 * 24 * 365)


@app.route("/favicon.ico")
def favicon_ico():
    return redirect(url_for("static", filename="favicon-google.png"), code=301)


@app.route("/healthz")
def healthz():
    return "ok"


@app.route("/robots.txt")
def robots():
    body = ("User-agent: *\nDisallow: /admin\nDisallow: /dashboard\nDisallow: /add\n"
            "Disallow: /my-favorites\n"
            f"Sitemap: {seo_url('sitemap')}\n")
    return Response(body, mimetype="text/plain")


@app.route("/sitemap.xml")
def sitemap():
    urls = [seo_url("index")]
    ids = db.session.scalars(select(Property.id).where(Property.status == "approved").order_by(Property.id))
    urls += [seo_url("property_detail", pid=i) for i in ids]
    xml = ('<?xml version="1.0" encoding="UTF-8"?>'
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
           + "".join(f"<url><loc>{escape(u)}</loc></url>" for u in urls) + "</urlset>")
    return Response(xml, mimetype="application/xml")


# --------------------------------------------------------------------------
# Favorites (saved properties)
# --------------------------------------------------------------------------
@app.route("/favorite/<int:pid>", methods=["POST"])
def toggle_favorite(pid):
    wants_json = request.headers.get("X-Requested-With") == "fetch"
    detail_url = url_for("property_detail", pid=pid)
    if g.user is None:
        login_url = url_for("login", next=detail_url)
        if wants_json:
            return jsonify(login_url=login_url), 401
        flash_t("flash_need_login")
        return redirect(login_url)

    prop = get_property_or_404(pid)
    if prop.status != "approved" and not can_manage(prop):
        abort(404)

    fav = db.session.scalar(select(Favorite).where(
        Favorite.user_id == g.user.id, Favorite.property_id == pid))
    if fav is None:
        db.session.add(Favorite(user_id=g.user.id, property_id=pid))
        favorited = True
    else:
        db.session.delete(fav)
        favorited = False
    try:
        db.session.commit()
    except IntegrityError:            # double click race: row already exists
        db.session.rollback()
        favorited = True

    if wants_json:
        return jsonify(favorited=favorited)
    return redirect(safe_next(request.form.get("next"), default=detail_url))


@app.route("/my-favorites")
@login_required
def my_favorites():
    props = db.session.scalars(
        select(Property)
        .join(Favorite, Favorite.property_id == Property.id)
        .where(Favorite.user_id == g.user.id, Property.status == "approved")
        .options(selectinload(Property.images))
        .order_by(Favorite.id.desc())).all()
    ids = {p.id for p in props}
    return render_template("favorites.html", props=[p.to_dict(ids) for p in props])


# --------------------------------------------------------------------------
# Accounts
# --------------------------------------------------------------------------
@app.route("/register", methods=["GET", "POST"])
def register():
    if g.user:
        return redirect(url_for("dashboard"))
    form = {}
    if request.method == "POST":
        form = request.form.to_dict()
        if rate_limited("register:" + client_ip()):
            flash_t("e_rate")
            return render_template("register.html", form=form), 429
        errors = []
        name = form.get("name", "").strip()
        email = form.get("email", "").strip().lower()
        phone = clean_whatsapp(form.get("phone"))
        password = form.get("password", "")
        if not name or len(name) > 80:
            errors.append("e_name")
        if not EMAIL_RE.match(email) or len(email) > 120:
            errors.append("e_email")
        if len(password) < 8 or len(password) > 200:
            errors.append("e_password_short")
        if phone and not 8 <= len(phone) <= 15:
            errors.append("e_whatsapp")
        if not errors and db.session.scalar(select(User.id).where(User.email == email)):
            errors.append("e_email_taken")
        if errors:
            for e in errors:
                flash_t(e)
        else:
            user = User(name=name, email=email, phone=phone,
                        password_hash=generate_password_hash(password))
            db.session.add(user)
            try:
                db.session.flush()
                record("registration", f"New user registered: {user.name}", actor=user)
                db.session.commit()
            except IntegrityError:
                db.session.rollback()
                flash_t("e_email_taken")
                return render_template("register.html", form=form)
            session.clear()
            set_session_identity(user)
            session.permanent = True
            flash_t("flash_welcome", "success")
            return redirect(safe_next(request.args.get("next")))
    return render_template("register.html", form=form)


@app.route("/login", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(url_for("dashboard"))
    form = {}
    if request.method == "POST":
        form = request.form.to_dict()
        email = form.get("email", "").strip().lower()
        if login_limited(email):
            flash_t("e_rate")
            return render_template("login.html", form=form), 429
        user = db.session.scalar(select(User).where(User.email == email))
        if user and not suspended(user) and check_password_hash(user.password_hash, form.get("password", "")):
            reset_login_limit(email)
            session.clear()
            set_session_identity(user)
            session.permanent = True
            flash_t("flash_logged_in", "success")
            return redirect(safe_next(request.args.get("next") or form.get("next")))
        record_event("failed_login", "low", "Credentials rejected", notify=False)
        flash_t("e_login")
    return render_template("login.html", form=form)


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash_t("flash_logged_out", "success")
    return redirect(url_for("index"))


# --------------------------------------------------------------------------
# Owner area: dashboard, add, edit, delete, close/reopen
# --------------------------------------------------------------------------
@app.route("/dashboard")
@login_required
def dashboard():
    props = db.session.scalars(
        select(Property).where(Property.owner_id == g.user.id)
        .options(selectinload(Property.images)).order_by(Property.id.desc())).all()
    return render_template("dashboard.html", props=[p.to_dict(private=True) for p in props])


@app.route("/add", methods=["GET", "POST"])
@app.route("/add/", methods=["GET", "POST"])
@app.route("/add-property", methods=["GET", "POST"])
@app.route("/add_property", methods=["GET", "POST"])
@login_required
def add_property():
    form = {"whatsapp_number": g.user.phone or "", "owner_name": g.user.name or ""}
    if request.method == "POST":
        form = request.form.to_dict()
        is_admin = bool(g.user.is_admin)
        data, errors = parse_property_form(request.form, is_admin)
        files = [f for f in request.files.getlist("images") if f and f.filename]
        doc_file = request.files.get("ownership_doc")
        if len(files) > MAX_IMAGES:
            errors.append("e_images_count")
        urls = []
        doc_ref = None
        if not errors:
            try:
                urls = save_images(files)
                doc_ref = save_ownership_doc(doc_file)
            except ImageError as e:
                for u in urls:
                    remove_upload(u)
                if e.key != "e_images_upload":
                    record_event("invalid_upload", "medium", "Upload rejected")
                errors.append(e.key)
        if errors:
            for e in errors:
                flash_t(e)
        else:
            prop = Property(owner_id=g.user.id,
                            status="approved" if is_admin else "pending",
                            is_verified=data["is_verified"],
                            ownership_doc=doc_ref)
            _apply_form(prop, data)
            prop.images = [Image(image_url=u) for u in urls]
            db.session.add(prop)
            try:
                db.session.flush()
                record("property_added", f"New property submitted: {prop.title}", prop, email=not is_admin)
                if doc_ref:
                    record("document_added", f"Ownership document received: {prop.title}", prop)
                db.session.commit()
            except Exception:
                db.session.rollback()
                for u in urls: remove_upload(u)
                remove_ownership_doc(doc_ref)
                raise
            send_pending_email()
            flash_t("flash_added" if is_admin else "flash_added_pending", "success")
            return redirect(url_for("dashboard"))
    return render_template("add_property.html", form=form, editing=False,
                           images=[], pid=None)


@app.route("/edit/<int:pid>", methods=["GET", "POST"])
@login_required
def edit_property(pid):
    prop = get_property_or_404(pid)
    if not can_manage(prop):
        abort(403)
    is_admin = bool(g.user.is_admin)
    form = _form_values(prop)
    if request.method == "POST":
        form = request.form.to_dict()
        data, errors = parse_property_form(request.form, is_admin)
        existing = {img.id: img for img in prop.images}
        to_delete = {int(raw) for raw in request.form.getlist("delete_image")
                     if raw.isdigit() and int(raw) in existing}
        files = [f for f in request.files.getlist("images") if f and f.filename]
        doc_file = request.files.get("ownership_doc")
        if len(existing) - len(to_delete) + len(files) > MAX_IMAGES:
            errors.append("e_images_count")
        urls = []
        new_doc_ref = None
        if not errors:
            try:
                urls = save_images(files)
                new_doc_ref = save_ownership_doc(doc_file)
            except ImageError as e:
                for u in urls:
                    remove_upload(u)
                if e.key != "e_images_upload":
                    record_event("invalid_upload", "medium", "Upload rejected")
                errors.append(e.key)
        if errors:
            for e in errors:
                flash_t(e)
        else:
            _apply_form(prop, data)
            old_doc = prop.ownership_doc
            if new_doc_ref:
                prop.ownership_doc = new_doc_ref
            if is_admin:
                prop.is_verified = data["is_verified"]
            elif prop.status != "closed":
                prop.status = "pending"
                prop.is_verified = False
            removed_urls = []
            for img_id in to_delete:
                removed_urls.append(existing[img_id].image_url)
                prop.images.remove(existing[img_id])
            for url in urls:
                prop.images.append(Image(image_url=url))
            record("property_edited", f"Property updated: {prop.title}", prop, email=not is_admin)
            if new_doc_ref:
                record("document_added", f"Ownership document received: {prop.title}", prop)
            commit_or_cleanup(urls, new_doc_ref)
            send_pending_email()
            for url in removed_urls:
                remove_upload(url)
            if new_doc_ref and old_doc:
                remove_ownership_doc(old_doc)
            flash_t("flash_updated", "success")
            return redirect(url_for("admin") if is_admin else url_for("dashboard"))
    gallery = [{"id": img.id, "url": img.image_url} for img in prop.images]
    return render_template("add_property.html", form=form, editing=True,
                           images=gallery, pid=pid)


@app.route("/delete/<int:pid>", methods=["POST"])
@login_required
def delete_property(pid):
    prop = get_property_or_404(pid)
    if not can_manage(prop):
        abort(403)
    urls = [img.image_url for img in prop.images]
    doc_ref = prop.ownership_doc
    record("property_deleted", f"Property deleted: {prop.title}", prop, admins=False)
    db.session.delete(prop)                      # cascades images + favorites
    db.session.commit()
    for url in urls:
        remove_upload(url)
    remove_ownership_doc(doc_ref)
    flash_t("flash_deleted", "success")
    back = request.form.get("back")
    return redirect(back if back in (url_for("admin"), url_for("dashboard"))
                    else url_for("dashboard"))


@app.route("/status/<int:pid>", methods=["POST"])
@login_required
def change_status(pid):
    prop = get_property_or_404(pid)
    if not can_manage(prop):
        abort(403)
    action = request.form.get("action")
    if action == "close" and prop.status == "approved":
        prop.status = "closed"
    elif action == "reopen" and prop.status == "closed":
        prop.status = "approved" if g.user.is_admin else "pending"
        if not g.user.is_admin:
            prop.is_verified = False
    else:
        abort(400)
    record("property_" + action, f"Property {action}: {prop.title}", prop, email=action == "reopen" and not g.user.is_admin)
    db.session.commit()
    send_pending_email()
    flash_t("flash_status", "success")
    return redirect(url_for("dashboard"))


# --------------------------------------------------------------------------
# Admin (approve / reject / verified toggle)
# --------------------------------------------------------------------------
@app.route("/admin")
@admin_required
def admin():
    props = db.session.scalars(
        select(Property)
        .options(selectinload(Property.images), selectinload(Property.owner))
        .order_by(case((Property.status == "pending", 0), else_=1), Property.id.desc())).all()
    rows = [p.to_dict(private=True) for p in props]
    if request.args.get("fragment") == "1":
        ctx = dict(props=rows, pending=[r for r in rows if r["status"] == "pending"], stats=snapshot(), activities=activity_rows())
        return jsonify(listings=render_template("_admin_listings.html", **ctx), stats_html=render_template("_admin_stats.html", **ctx), recent=render_template("_admin_recent.html", **ctx), stats=ctx["stats"])
    return render_template("admin.html", props=rows,
                           pending=[r for r in rows if r["status"] == "pending"],
                           stats=snapshot(), activities=activity_rows(), fragment=False)


@app.route("/admin/action/<int:pid>", methods=["POST"])
@admin_required
def admin_action(pid):
    prop = get_property_or_404(pid)
    action = request.form.get("action")
    if action == "approve":
        prop.status = "approved"
        prop.reject_reason = None
    elif action == "reject":
        reason = (request.form.get("reason") or "").strip()
        if not reason or len(reason) > 5000:
            flash("Qor sababta diidmada (1–5000 xaraf)." if current_lang() == "so"
                  else "Enter a rejection reason (1–5000 characters).", "error")
            return redirect(url_for("admin"))
        prop.status = "rejected"
        prop.reject_reason = reason
    elif action == "verify":
        prop.is_verified = True
    elif action == "unverify":
        prop.is_verified = False
    elif action == "verify_location":
        # This is an explicit staff confirmation, not automatic GPS proof.
        from datetime import datetime, timezone
        prop.location_verified_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    elif action == "unverify_location":
        prop.location_verified_at = None
    elif action == "close":
        prop.status = "closed"

    else:
        abort(400)
    labels = {"approve": "approved", "reject": "rejected", "verify": "verified", "unverify": "verification removed", "verify_location": "location checked by EJAR",
              "unverify_location": "location verification removed", "close": "closed"}
    record("moderation_" + action, f"Your property {prop.title}: {labels[action]}", prop, owner=True, admins=False)
    db.session.commit()
    flash_t("flash_status", "success")
    return redirect(url_for("admin"))

@app.route("/admin/doc/<int:pid>")
@admin_required
def admin_view_doc(pid):
    prop = get_property_or_404(pid)
    if not prop.ownership_doc:
        abort(404)
    ref = prop.ownership_doc
    if ref.startswith(DOC_PREFIX):
        name = ref[len(DOC_PREFIX):]
        if not USE_SUPABASE or not re.fullmatch(r"[a-f0-9]{32}\.(pdf|jpg|jpeg|png)", name):
            abort(404)
        try:
            result = _storage_request("GET", f"object/authenticated/{DOC_BUCKET}/{name}")
        except Exception:
            abort(502)
        response = Response(result.content, mimetype="application/octet-stream")
        response.headers["Content-Disposition"] = f'attachment; filename="{name}"'
    elif ref.startswith("http"):
        # Old externally hosted documents require migration; never redirect to a public URL.
        abort(404)
    else:
        response = send_from_directory(PRIVATE_DOC_DIR, os.path.basename(ref), as_attachment=True)
    response.headers["Cache-Control"] = "private, no-store"
    return response

# --------------------------------------------------------------------------
# Errors
# --------------------------------------------------------------------------
def _error(code, key):
    return render_template("error.html", code=code, message_key=key), code


@app.errorhandler(400)
def err400(_e):
    return _error(400, "err_400")


@app.errorhandler(403)
def err403(_e):
    return _error(403, "err_403")


@app.errorhandler(404)
def err404(_e):
    return _error(404, "err_404")


@app.errorhandler(413)
def err413(_e):
    return _error(413, "err_413")


@app.errorhandler(500)
def err500(_e):
    return _error(500, "err_500")


register_routes(app, admin_required, login_required)
register_security(app, admin_required)
register_password_routes(app, login_required, flash_t, current_lang, EMAIL_RE)

# Create tables / admin / samples on import so gunicorn works too.
init_db()

if __name__ == "__main__":
    app.run(debug=not IS_PROD, port=int(os.environ.get("PORT", 5000)))
