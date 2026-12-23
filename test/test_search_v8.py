"""V8 isolated local regression tests. Do not use a production database."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.parse import urlencode
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from search_v8 import validate_numbers, search_return_url

class ValidationTests(unittest.TestCase):
    def test_numbers(self):
        self.assertEqual(validate_numbers({'min_bedrooms': '2'})['min_bedrooms'], 2)
        self.assertEqual(validate_numbers({'max_price': '280.50'})['max_price'], 280.50)
        for data in ({'min_price':'-1'}, {'max_price':'NaN'}, {'min_bedrooms':'2.5'},
                     {'min_bedrooms':'101'}, {'min_price':'300','max_price':'200'},
                     {'min_size':'-1'}, {'max_price':'inf'}):
            with self.subTest(data=data), self.assertRaises(ValueError):
                validate_numbers(data)

    def test_safe_return(self):
        for url in ('https://evil.invalid', '//evil.invalid','/admin', '/\\evil.invalid',
                    '/?min_price=-1','/\n/evil.invalid','/?q=x#fragment'):
            self.assertEqual(search_return_url(url), '/')
        self.assertEqual(search_return_url('/?type=Rent&city=Bosaso&max_price=300&other=1'),
                         '/?city=Bosaso&status=Rent&max_price=300')

class SearchIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        for k in ('RENDER','DATABASE_URL','SUPABASE_URL','SUPABASE_SECRET_KEY','CLOUDINARY_URL',
                  'RENDER_EXTERNAL_URL','ADMIN_EMAIL','ADMIN_PASSWORD','RESEND_API_KEY','EMAIL_FROM'):
            os.environ.pop(k, None)
        os.environ.update(DATA_DIR=cls.tmp.name, SEED_SAMPLES='0', SECRET_KEY='local-v8-test',
                          PUBLIC_BASE_URL='http://127.0.0.1:5000')
        from app import app
        from models import db, Property
        cls.app = app
        with app.app_context():
            for title, beds, price, status in [('One',1,100,'approved'),('Two',2,280,'approved'),
                    ('Three',3,400,'approved'),('Three in title only',None,200,'approved'),
                    ('Pending',2,200,'pending'),('Closed',3,200,'closed')]:
                db.session.add(Property(title=title, bedrooms=beds, price=price, status=status,
                    type='Rent', category='House', city='Bosaso', neighborhood='Test',
                    latitude=11.28, longitude=49.18, whatsapp_number='252900000000'))
            db.session.commit()
        cls.client = app.test_client()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_min_bedrooms(self):
        data = self.client.get('/api/properties?min_bedrooms=2').get_json()
        self.assertEqual({p['title'] for p in data}, {'Two','Three'})
        data = self.client.get('/api/properties?min_bedrooms=2&max_price=300&city=Bosaso&status=Rent').get_json()
        self.assertEqual([p['title'] for p in data], ['Two'])
        self.assertEqual(len(self.client.get('/api/properties').get_json()), 4)

    def test_api_invalid(self):
        for query in ('min_bedrooms=2.5','min_price=-1','min_price=300&max_price=200','max_price=NaN'):
            self.assertEqual(self.client.get('/api/properties?'+query).status_code, 400)

    def test_detail_return_and_share(self):
        p = self.client.get('/api/properties?min_bedrooms=2&max_price=300').get_json()[0]
        path = '/property/'+str(p['id'])
        resp = self.client.get(path+'?'+urlencode({'return_to':'/?city=Bosaso&status=Rent&max_price=300'}))
        html = resp.get_data(as_text=True)
        self.assertEqual(resp.status_code, 200)
        self.assertIn('href="/?city=Bosaso&amp;status=Rent&amp;max_price=300"', html)
        self.assertIn('rel="canonical" href="http://127.0.0.1:5000'+path+'"', html)
        self.assertIn('Ask about this property', html)
        self.assertNotIn('Ask the EJAR office', html)
        self.assertIn('href="/" class="text-sm text-blue-700 hover:underline"', self.client.get(path+'?return_to=//evil.invalid').get_data(as_text=True))

if __name__ == '__main__':
    unittest.main()
