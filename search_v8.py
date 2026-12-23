"""Public search validation and strictly local search return URLs."""
import math
from urllib.parse import parse_qsl, urlencode, urlsplit

FIELDS = ('q', 'city', 'location', 'property_type', 'status', 'min_price',
          'max_price', 'min_bedrooms', 'min_size', 'furnishing', 'availability',
          'verified_location')
ALIASES = {'type': 'status', 'category': 'property_type', 'neighborhood': 'location'}


def validate_numbers(args):
    """Return parsed numbers or raise ValueError with the field name."""
    values = {}
    for field in ('min_price', 'max_price', 'min_bedrooms', 'min_size'):
        raw = args.get(field)
        if raw is None or str(raw).strip() == '':
            values[field] = None
            continue
        try:
            n = float(raw)
            if not math.isfinite(n) or n < 0:
                raise ValueError()
            if field == 'min_bedrooms' and (n > 100 or not n.is_integer()):
                raise ValueError()
        except (ValueError, OverflowError, TypeError):
            raise ValueError(field) from None
        values[field] = int(n) if field == 'min_bedrooms' else n
    low, high = values['min_price'], values['max_price']
    if low is not None and high is not None and low > high:
        raise ValueError('price_range')
    return values


def search_return_url(target):
    """Only permit the public index with recognized filter parameters."""
    if not isinstance(target, str) or len(target) > 4096 or not target.startswith('/'):
        return '/'
    if target.startswith('//') or '\\' in target or any(ord(c) < 32 for c in target):
        return '/'
    try:
        parts = urlsplit(target)
        if parts.scheme or parts.netloc or parts.path != '/' or parts.fragment:
            return '/'
        pairs = parse_qsl(parts.query, max_num_fields=30)
    except ValueError:
        return '/'
    data = {}
    for key, value in pairs:
        if key in FIELDS:
            data[key] = value
    for key, value in pairs:
        if key in ALIASES:
            data.setdefault(ALIASES[key], value)
    try:
        validate_numbers(data)
    except ValueError:
        return '/'
    query = urlencode([(k, data[k]) for k in FIELDS if data.get(k)])
    return '/?' + query if query else '/'
