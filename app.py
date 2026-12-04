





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
from collections import defaultdict, deque
from functools import wraps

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




