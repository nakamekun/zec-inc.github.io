import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class OverlayCameraTests(unittest.TestCase):
    def test_localized_listing_and_gallery(self):
        sitemap = (ROOT / "sitemap.xml").read_text()
        for lang, suffix, country in (("en", "", "us"), ("ja", "ja/", "jp")):
            with self.subTest(lang=lang):
                href = f"/apps/overlay-camera/{suffix}"
                page = (ROOT / href.strip("/") / "index.html").read_text()
                self.assertIn(f"https://apps.apple.com/{country}/app/id6849450724", page)
                self.assertIn(f"<loc>https://zec-inc.jp{href}</loc>", sitemap)
                for category in ("", "photo-memory/"):
                    listing = (ROOT / f"apps/{category}{suffix}index.html").read_text()
                    target = "overlay-camera/" if not category and not suffix else href
                    self.assertIn(f'href="{target}"', listing)
                for i in range(1, 6):
                    shot = f"assets/apps/overlay-camera/screenshots/{lang}/{i:02}.jpg"
                    self.assertTrue((ROOT / shot).is_file())
                    self.assertIn(f'src="/{shot}"', page)

    def test_store_identity(self):
        for suffix in ("", "-jp"):
            cache = ROOT / f"data/app-store-lookup-cache{suffix}.json"
            results = json.loads(cache.read_text())["results"]
            matches = [r.get("bundleId") for r in results if r.get("trackId") == 6849450724]
            self.assertEqual(matches, ["com.zec.OverlayCamera"])
