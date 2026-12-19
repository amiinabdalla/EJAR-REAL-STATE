"""V6 property metadata, validation and additive schema definitions (no Flask dependency)."""
import math
from datetime import date

# Nullable columns avoid fabricating facts for old listings.
COLUMN_TYPES = {
    'bedrooms': 'INTEGER', 'bathrooms': 'INTEGER', 'living_rooms': 'INTEGER',
    'size_m2': 'FLOAT', 'floors': 'INTEGER', 'floor_number': 'INTEGER',
    'land_length_m': 'FLOAT', 'land_width_m': 'FLOAT', 'parking_spaces': 'INTEGER',
    'furnishing': 'VARCHAR(20)', 'electricity': 'VARCHAR(20)', 'water': 'VARCHAR(20)',
    'availability': 'VARCHAR(20)', 'available_from': 'VARCHAR(10)',
    'rental_deposit': 'FLOAT', 'street_name': 'VARCHAR(120)',
    'nearby_landmarks': 'VARCHAR(500)', 'location_verified_at': 'VARCHAR(19)',
}
FORM_FIELDS = tuple(k for k in COLUMN_TYPES if k != 'location_verified_at')
NUMBERS = {
    'bedrooms': (int, 0, 100), 'bathrooms': (int, 0, 100), 'living_rooms': (int, 0, 100),
    'size_m2': (float, 0.01, 100000000), 'floors': (int, 1, 200),
    'floor_number': (int, 0, 200), 'land_length_m': (float, 0.01, 100000),
    'land_width_m': (float, 0.01, 100000), 'parking_spaces': (int, 0, 10000),
    'rental_deposit': (float, 0, 1000000000),
}
CHOICES = {
    'furnishing': ('furnished', 'unfurnished', 'semi_furnished'),
    'electricity': ('available', 'not_available'), 'water': ('available', 'not_available'),
    'availability': ('available', 'from_date', 'occupied'),
}
LOCATION_FIELDS = ('city', 'neighborhood', 'latitude', 'longitude', 'street_name', 'nearby_landmarks')


def applicable(field, category, purpose):
    if field in ('bedrooms', 'living_rooms'):
        return category in ('House', 'Apartment')
    if field in ('bathrooms', 'parking_spaces', 'furnishing'):
        return category in ('House', 'Apartment', 'Commercial')
    if field == 'floors':
        return category in ('House', 'Commercial')
    if field == 'floor_number':
        return category in ('Apartment', 'Commercial')
    if field in ('land_length_m', 'land_width_m'):
        return category == 'Land'
    if field == 'rental_deposit':
        return purpose == 'Rent'
    return True


def parse_details(form, category, purpose):
    data, errors = {}, []
    for key in FORM_FIELDS:
        raw = (form.get(key) or '').strip() if applicable(key, category, purpose) else ''
        if not raw:
            data[key] = None
            continue
        try:
            if key in NUMBERS:
                cast, low, high = NUMBERS[key]
                value = cast(raw)
                if not math.isfinite(value) or not low <= value <= high:
                    raise ValueError()
            elif key in CHOICES:
                if raw not in CHOICES[key]:
                    raise ValueError()
                value = raw
            elif key == 'available_from':
                if not form.get('availability') == 'from_date':
                    data[key] = None
                    continue
                value = date.fromisoformat(raw).isoformat()
                if value != raw:
                    raise ValueError()
            else:
                if len(raw) > (120 if key == 'street_name' else 500):
                    raise ValueError()
                value = raw
            data[key] = value
        except (ValueError, OverflowError):
            data[key] = None
            errors.append(key)
    if data.get('availability') == 'from_date' and not data.get('available_from'):
        if 'available_from' not in errors:
            errors.append('available_from')
    if data.get('availability') != 'from_date':
        data['available_from'] = None
    return data, errors


def migration_statements(existing, postgres=False):
    """Identifiers and types are fixed code literals, never request input."""
    clause = 'IF NOT EXISTS ' if postgres else ''
    return [f'ALTER TABLE properties ADD COLUMN {clause}{name} {sql_type}'
            for name, sql_type in COLUMN_TYPES.items() if name not in existing]


def location_changed(prop, data):
    for key in LOCATION_FIELDS:
        old, new = getattr(prop, key, None), data.get(key)
        if key in ('latitude', 'longitude') and old is not None and new is not None:
            if abs(old - new) > 0.000001:
                return True
        elif (old or None) != (new or None):
            return True
    return False
