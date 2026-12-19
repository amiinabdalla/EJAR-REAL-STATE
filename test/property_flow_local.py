"""Optional full Flask integration test: python test/property_flow_local.py.
Uses isolated SQLite, sample accounts and mocked email; never production.
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
tmp = tempfile.TemporaryDirectory()
for key in ("RENDER","DATABASE_URL","SUPABASE_URL","SUPABASE_SECRET_KEY","CLOUDINARY_URL",
            "RENDER_EXTERNAL_URL","ADMIN_EMAIL","ADMIN_PASSWORD","RESEND_API_KEY","EMAIL_FROM"):
    os.environ.pop(key,None)
os.environ.update(DATA_DIR=tmp.name, SEED_SAMPLES="0", SECRET_KEY="local-test-only",
                  PUBLIC_BASE_URL="http://127.0.0.1:5000")
from app import app
from models import db, Property
from sqlalchemy import select

class PropertyFlow(unittest.TestCase):
    def post(self, client, path, **fields):
        client.get('/' if path.startswith('/admin/action/') else path)
        with client.session_transaction() as state:
            csrf=state['_csrf']
        return client.post(path,data=dict(_csrf=csrf,**fields))

    def test_owner_add_admin_confirm_edit_and_filter(self):
        owner=app.test_client()
        admin=app.test_client()
        self.assertEqual(self.post(owner,'/register',name='Test owner',email='owner@example.invalid',password='test12345',phone='252907123456').status_code,302)
        self.assertEqual(self.post(admin,'/login',email='admin@bosaso.local',password='admin123').status_code,302)
        fields=dict(owner_name='Test owner',owner_role='Owner',title='Test house',description='Local test',
                    price='350',type='Rent',category='House',city='Bosaso',neighborhood='Baalade',
                    latitude='11.28',longitude='49.18',whatsapp_number='252907123456',
                    bedrooms='3',size_m2='180',water='available',rental_deposit='0',
                    street_name='Test road',nearby_landmarks='Test school',availability='available')
        with patch('app.send_pending_email'):
            self.assertEqual(self.post(owner,'/add_property',**fields).status_code,302)
            with app.app_context():
                prop=db.session.scalar(select(Property).where(Property.title=='Test house'))
                pid=prop.id
                self.assertEqual(prop.bedrooms,3)
                self.assertIsNone(prop.location_verified_at)
            path=f'/admin/action/{pid}'
            self.assertEqual(self.post(owner,path,action='verify_location').status_code,403)
            self.assertEqual(self.post(admin,path,action='approve').status_code,302)
            self.assertEqual(self.post(admin,path,action='verify_location').status_code,302)
            public=app.test_client()
            found=public.get('/api/properties?min_bedrooms=3&min_size=150&verified_location=1').get_json()
            self.assertEqual(len(found),1)
            self.assertTrue(found[0]['location_verified'])
            self.assertNotIn('ownership_doc',found[0])
            self.assertEqual(public.get('/property/'+str(pid)).status_code,200)
            self.assertEqual(public.get('/api/properties?min_bedrooms=4').get_json(),[])
            fields['latitude']='11.281'
            self.assertEqual(self.post(owner,f'/edit/{pid}',**fields).status_code,302)
            with app.app_context():
                prop=db.session.get(Property,pid)
                self.assertIsNone(prop.location_verified_at)
                self.assertEqual(prop.status,'pending')
            self.assertEqual(public.get('/api/properties').get_json(),[])

if __name__=='__main__':
    try: unittest.main()
    finally: tmp.cleanup()
