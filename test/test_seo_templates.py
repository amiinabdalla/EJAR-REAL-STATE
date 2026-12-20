"""Offline render checks; no database or production credentials."""
import json
import re
import struct
import unittest
from pathlib import Path
from jinja2 import Environment, FileSystemLoader, select_autoescape
from property_v6 import FORM_FIELDS

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = "https://ejar-real-state.onrender.com"


def url(endpoint, **kw):
    if endpoint == "index":
        return "/"
    if endpoint == "static":
        return "/static/" + kw["filename"]
    if endpoint == "property_detail":
        return "/property/" + str(kw["pid"])
    return "/" + endpoint


class SEOTests(unittest.TestCase):
    def setUp(self):
        self.env = Environment(loader=FileSystemLoader(ROOT / "templates"),
                               autoescape=select_autoescape(["html"]))
        self.env.globals.update(
            seo_url=lambda endpoint, **kw: ORIGIN + url(endpoint, **kw),
            url_for=url, csrf_token=lambda: "test",
            get_flashed_messages=lambda **kw: [],
        )
        self.ctx = dict(
            lang="en", brand="EJAR", current_user=None, t=lambda key, **kw: key,
            cities=["Bosaso"], city_centers={}, areas_by_city={},
            puntland_center=[8.9, 48.9], puntland_zoom=7, js_t={}, map_cfg={},
            google_maps_key="", google_embed_key="", admin_whatsapp="",
            property_applicable=lambda *args: True, manageable=False,
            owner_name=None, plus_code="", seo_canonical=ORIGIN + "/",
        )

    def render(self, template, **kw):
        return self.env.get_template(template).render(**(self.ctx | kw))

    def test_home_schema_and_verification(self):
        for lang in ("en", "so"):
            html = self.render("index.html", lang=lang)
            data = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S).group(1))
            website, org = data["@graph"]
            self.assertEqual(website["name"], "EJAR Real Estate")
            self.assertEqual(website["url"], ORIGIN + "/")
            self.assertEqual(org["logo"], ORIGIN + "/static/favicon-google.png")
            self.assertIn('name="google-site-verification"', html)
            self.assertIn('rel="canonical" href="' + ORIGIN + '/"', html)
            self.assertNotIn('content="noindex"', html)
            self.assertIn('rel="icon" type="image/png" sizes="192x192"', html)

    def test_property_public_and_draft(self):
        p = dict.fromkeys(FORM_FIELDS)
        p.update(id=3, title='Test & "House"', status="approved", description="A test",
                 neighborhood="Baalade", city="Bosaso", price=200, type="Rent",
                 category="House", images=["/uploads/test.jpg"], is_favorite=False,
                 is_verified=False, latitude=11.28, longitude=49.18, location_verified=False)
        canon = ORIGIN + "/property/3"
        html = self.render("property.html", p=p, seo_canonical=canon)
        self.assertIn('rel="canonical" href="' + canon + '"', html)
        self.assertIn(ORIGIN + "/uploads/test.jpg", html)
        self.assertIn('Test &amp; &#34;House&#34;', html)
        self.assertNotIn('content="noindex"', html)
        p["status"] = "pending"
        html = self.render("property.html", p=p, seo_canonical=None)
        self.assertIn('name="robots" content="noindex"', html)
        self.assertNotIn('rel="canonical"', html)
        self.assertNotIn('property="og:image" content="' + ORIGIN + '/uploads/test.jpg"', html)

    def test_asset_files(self):
        data = (ROOT / "static/favicon-google.png").read_bytes()
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(struct.unpack(">II", data[16:24]), (192, 192))
        self.assertTrue((ROOT / "static/ejar-logo.jpg").is_file())


if __name__ == "__main__":
    unittest.main()
