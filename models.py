"""
Database models (Flask-SQLAlchemy).

Table and column names are identical to the previous raw-SQL version, so an
existing database (SQLite or PostgreSQL) keeps working. Only the new
`favorites` table is added automatically by db.create_all().
"""
from datetime import datetime, timezone

from sqlalchemy import Integer, TypeDecorator, UniqueConstraint
from flask_sqlalchemy import SQLAlchemy
from property_v6 import FORM_FIELDS

db = SQLAlchemy()


class IntBool(TypeDecorator):
    """A real Python bool in the code, stored as 0/1 INTEGER in the database.

    Older databases created by this project store is_verified / is_admin as
    INTEGER. This type keeps them compatible on SQLite *and* PostgreSQL while
    the code only ever sees True / False.
    """
    impl = Integer
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return None if value is None else int(bool(value))

    def process_result_value(self, value, dialect):
        return None if value is None else bool(value)


def _now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


# --------------------------------------------------------------------------
class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    phone = db.Column(db.String(20))
    password_hash = db.Column(db.String(255), nullable=False)
    is_admin = db.Column(IntBool, nullable=False, default=False)
    created_at = db.Column(db.String(19), nullable=False, default=_now)

    properties = db.relationship("Property", back_populates="owner")
    favorites = db.relationship("Favorite", back_populates="user",
                                cascade="all, delete-orphan")


# --------------------------------------------------------------------------
class Property(db.Model):
    __tablename__ = "properties"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(120), nullable=False)
    description = db.Column(db.Text)
    price = db.Column(db.Float, nullable=False)
    # "Rent" | "Sale"   (the search filter calls this `status`)
    type = db.Column(db.String(10), nullable=False)
    # "House" | "Apartment" | "Land" | "Commercial"   (filter: `property_type`)
    category = db.Column(db.String(20), nullable=False)
    # City / town in Puntland (e.g. Bosaso, Garowe, Galkayo). Existing rows default to Bosaso.
    city = db.Column(db.String(40), nullable=False, default="Bosaso", server_default="Bosaso")
    neighborhood = db.Column(db.String(60), nullable=False)   # filter: `location`
    latitude = db.Column(db.Float, nullable=False)
    longitude = db.Column(db.Float, nullable=False)
    whatsapp_number = db.Column(db.String(20), nullable=False)
    # Verification badge. Boolean in code, INTEGER 0/1 in the database.
    is_verified = db.Column(IntBool, nullable=False, default=False)
    created_at = db.Column(db.String(19), nullable=False, default=_now)
    owner_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    # moderation state: pending | approved | rejected | closed
    status = db.Column(db.String(10), nullable=False, default="approved")
    reject_reason = db.Column(db.Text, nullable=True)
    owner_name = db.Column(db.String(120), nullable=True)
    owner_role = db.Column(db.String(30), nullable=False, default="Owner", server_default="Owner")
    ownership_doc = db.Column(db.String(255), nullable=True)
    bedrooms = db.Column(db.Integer, nullable=True)
    bathrooms = db.Column(db.Integer, nullable=True)
    living_rooms = db.Column(db.Integer, nullable=True)
    size_m2 = db.Column(db.Float, nullable=True)
    floors = db.Column(db.Integer, nullable=True)
    floor_number = db.Column(db.Integer, nullable=True)
    land_length_m = db.Column(db.Float, nullable=True)
    land_width_m = db.Column(db.Float, nullable=True)
    parking_spaces = db.Column(db.Integer, nullable=True)
    furnishing = db.Column(db.String(20), nullable=True)
    electricity = db.Column(db.String(20), nullable=True)
    water = db.Column(db.String(20), nullable=True)
    availability = db.Column(db.String(20), nullable=True)
    available_from = db.Column(db.String(10), nullable=True)
    rental_deposit = db.Column(db.Float, nullable=True)
    street_name = db.Column(db.String(120), nullable=True)
    nearby_landmarks = db.Column(db.String(500), nullable=True)
    location_verified_at = db.Column(db.String(19), nullable=True)
    owner = db.relationship("User", back_populates="properties")
    # One-to-many: a property has many images
    images = db.relationship("Image", back_populates="property",
                             cascade="all, delete-orphan", order_by="Image.id")
    favorites = db.relationship("Favorite", back_populates="property",
                                cascade="all, delete-orphan")

    def to_dict(self, favorite_ids=None, private=False):
        """Plain dict used by the templates and the JSON API.

        private=True adds owner details + image ids (dashboard / admin / edit).
        Never use private=True for the public API.
        """
        data = {
            "id": self.id,
            "title": self.title,
            "description": self.description or "",
            "price": self.price,
            "type": self.type,
            "category": self.category,
            "city": self.city,
            "neighborhood": self.neighborhood,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "is_verified": bool(self.is_verified),
            "created_at": self.created_at,
            "status": self.status,
            "images": [img.image_url for img in self.images],
            "is_favorite": bool(favorite_ids and self.id in favorite_ids),
        }
        data.update({field: getattr(self, field) for field in FORM_FIELDS})
        data["location_verified"] = bool(self.location_verified_at)
        if private:
            data["location_verified_at"] = self.location_verified_at
            data["whatsapp_number"] = self.whatsapp_number
            data["owner_id"] = self.owner_id
            data["owner_email"] = self.owner.email if self.owner else None
            data["image_list"] = [{"id": img.id, "url": img.image_url} for img in self.images]
            data["owner_name"] = self.owner_name or (self.owner.name if self.owner else None)
            data["owner_role"] = self.owner_role or "Owner"
            data["ownership_doc"] = self.ownership_doc
            data["reject_reason"] = self.reject_reason
        return data


# --------------------------------------------------------------------------
class Image(db.Model):
    """One photo of a property (table name kept from the first version)."""
    __tablename__ = "property_images"

    id = db.Column(db.Integer, primary_key=True)
    property_id = db.Column(db.Integer, db.ForeignKey("properties.id", ondelete="CASCADE"),
                            nullable=False, index=True)
    image_url = db.Column(db.Text, nullable=False)

    property = db.relationship("Property", back_populates="images")


# --------------------------------------------------------------------------
class Favorite(db.Model):
    """A user's saved (hearted) property. One row per user + property."""
    __tablename__ = "favorites"
    __table_args__ = (
        UniqueConstraint("user_id", "property_id", name="uq_favorite_user_property"),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"),
                        nullable=False, index=True)
    property_id = db.Column(db.Integer, db.ForeignKey("properties.id", ondelete="CASCADE"),
                            nullable=False, index=True)
    created_at = db.Column(db.String(19), nullable=False, default=_now)

    user = db.relationship("User", back_populates="favorites")
    property = db.relationship("Property", back_populates="favorites")
