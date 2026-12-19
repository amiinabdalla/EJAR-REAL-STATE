import sqlite3
import unittest
from types import SimpleNamespace

from property_v6 import COLUMN_TYPES, FORM_FIELDS, applicable, parse_details, migration_statements, location_changed


class PropertyV6Tests(unittest.TestCase):
    def test_legacy_and_zero(self):
        data, errors = parse_details({}, 'House', 'Rent')
        self.assertFalse(errors)
        self.assertEqual(set(data), set(FORM_FIELDS))
        self.assertTrue(all(v is None for v in data.values()))
        data, errors = parse_details({'bedrooms': '0', 'parking_spaces': '0', 'rental_deposit': '0', 'size_m2': '180.5'}, 'House', 'Rent')
        self.assertFalse(errors)
        self.assertEqual(data['bedrooms'], 0)
        self.assertEqual(data['parking_spaces'], 0)
        self.assertEqual(data['rental_deposit'], 0)
        self.assertEqual(data['size_m2'], 180.5)

    def test_category_specific(self):
        data, errors = parse_details({'bedrooms': '5', 'land_length_m': '30', 'land_width_m': '20', 'rental_deposit': '100'}, 'Land', 'Sale')
        self.assertFalse(errors)
        self.assertIsNone(data['bedrooms'])
        self.assertIsNone(data['rental_deposit'])
        self.assertEqual(data['land_length_m'], 30)
        self.assertTrue(applicable('floor_number', 'Apartment', 'Rent'))
        self.assertFalse(applicable('floor_number', 'House', 'Rent'))

    def test_validation(self):
        for field, val in [('bedrooms','1.5'), ('size_m2','nan'), ('parking_spaces','-1'), ('water','wrong'), ('street_name','a'*121), ('rental_deposit','inf')]:
            _, errors = parse_details({field:val}, 'House','Rent')
            self.assertIn(field, errors)
        _,errors = parse_details({'availability':'from_date','available_from':'2026-02-30'},'House','Rent')
        self.assertIn('available_from',errors)
        data,errors = parse_details({'availability':'from_date','available_from':'2027-01-01'},'House','Rent')
        self.assertFalse(errors)
        self.assertEqual(data['available_from'],'2027-01-01')

    def test_migration_preserves_legacy_rows(self):
        con = sqlite3.connect(':memory:')
        con.execute('CREATE TABLE properties (id INTEGER PRIMARY KEY, title TEXT, price FLOAT)')
        con.execute("INSERT INTO properties VALUES (1,'Old house',350)")
        for _ in range(2):
            existing = {r[1] for r in con.execute('PRAGMA table_info(properties)')}
            for statement in migration_statements(existing):
                con.execute(statement)
        self.assertEqual(con.execute('SELECT id,title,price,bedrooms,location_verified_at FROM properties').fetchone(),(1,'Old house',350,None,None))
        self.assertTrue(set(COLUMN_TYPES) <= {r[1] for r in con.execute('PRAGMA table_info(properties)')})
        self.assertTrue(all('IF NOT EXISTS' in s for s in migration_statements(set(),True)))

    def test_location_change_resets_review(self):
        info = dict(city='Bosaso',neighborhood='Baalade',latitude=11.28,longitude=49.18,street_name=None,nearby_landmarks=None)
        p = SimpleNamespace(**info,location_verified_at='2026-12-19 09:00:00')
        self.assertFalse(location_changed(p, info))
        self.assertTrue(location_changed(p, dict(info,latitude=11.281)))
        self.assertTrue(location_changed(p, dict(info,street_name='Main road')))

if __name__ == '__main__':
    unittest.main()
