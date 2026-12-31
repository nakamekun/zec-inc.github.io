"""Offline checks for localized editorial copy and its published HTML."""
import html
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import update_apps_page as gen
import validate_apps_pages as validator
from validate_wrap import Labels


STORES = {
    "pt-br": ("pt-BR", "br", "BRL"), "pl": ("pl", "pl", "PLN"),
    "it": ("it", "it", "EUR"), "es": ("es", "es", "EUR"),
    "fr": ("fr", "fr", "EUR"), "de": ("de", "de", "EUR"),
}
REGIONS = {
    "blur-before-share": set(STORES),
    "foot-size-check": set(STORES),
    "ocr-copy": {"es", "pt-br", "pl", "it"},
    "voicecopy-audio-to-text": {"it", "es"},
}


def alternates(page):
    return re.findall(r'<link rel="alternate" hreflang="([^"]+)" href="([^"]+)"', page)


class RegionPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.apps = {v["slug"]: v for v in json.loads(gen.DETAIL_OVERRIDES.read_text()).values() if "slug" in v}
        cls.sitemap = gen.SITEMAP_XML.read_text()
        cls.llms = gen.LLMS_TXT.read_text()

    def pages(self):
        for slug, locales in REGIONS.items():
            for code in sorted(locales):
                path = ROOT / "apps" / slug / code / "index.html"
                yield slug, code, path

    def test_only_selected_pairs_and_existing_ocr_pages(self):
        for slug, locales in REGIONS.items():
            expected = locales | ({"fr", "de"} if slug == "ocr-copy" else set())
            self.assertEqual(self.apps[slug]["locales"].keys() & STORES.keys(), expected)
            actual = {p.parent.name for p in (ROOT / "apps" / slug).glob("*/index.html")}
            self.assertEqual(actual & STORES.keys(), expected)

    def test_editorial_spacing_survives_generation(self):
        self.assertEqual(gen.override_list(["  23,5\u00a0cm\n  de largo "], []),
                         ["23,5\u00a0cm de largo"])
        faq = [{"question": "Et sur une photo\u202f?", "answer": "Touchez «\u00a0Noir\u00a0»."}]
        self.assertEqual(gen.override_faq(faq, []), faq)
        page = (ROOT / "apps/foot-size-check/es/index.html").read_text()
        self.assertIn("23,5\u00a0cm", page)

    def test_child_foot_guide_discovery_and_reciprocal_links(self):
        base = "/guides/child-foot-size/"
        locales = ("en", "ja", "ko", "zh-Hant", "de", "fr", "it", "es", "pl", "pt-BR")
        paths = {lang: base + ("" if lang == "en" else lang.lower() + "/") for lang in locales}
        expected = [(lang, gen.SITE_ORIGIN + path) for lang, path in paths.items()]
        expected.append(("x-default", gen.SITE_ORIGIN + base))
        for lang, path in paths.items():
            with self.subTest(lang=lang):
                url = gen.SITE_ORIGIN + path
                guide = ROOT / path.lstrip("/") / "index.html"
                page = validator.parse_page(guide)
                self.assertEqual(page.canonical, url)
                self.assertCountEqual(alternates(guide.read_text()), expected)
                for other in paths.values():
                    if other != path:
                        self.assertIn(other, page.links)
                self.assertIn(f"<loc>{url}</loc>", self.sitemap)
                self.assertIn(url, self.llms)
                app = path.replace(base, "/apps/foot-size-check/")
                self.assertIn(app, page.links)
                for source in (app, "/guides/", "/guides/en/"):
                    self.assertIn(path, validator.parse_page(ROOT / source.lstrip("/") / "index.html").links)

    def test_child_foot_steps_faq_and_phone_option(self):
        for lang in ("en", "de", "fr", "it", "es", "pl", "pt-br"):
            with self.subTest(lang=lang):
                folder = ROOT / "guides/child-foot-size" / ("" if lang == "en" else lang)
                path = folder / "index.html"
                page = validator.parse_page(path)
                main = path.read_text().split("<main", 1)[1].split("</main>", 1)[0]
                option = main.split('<section class="phone-measure">')[1].split("</section>")[0]
                self.assertLess(main.index(option), main.index("<ol>", main.index("</nav>")))
                if lang == "pt-br":
                    self.assertIn('<img src="/assets/apps/foot-size-check/screenshots/pt-br/01.jpg"', option)
                else:
                    self.assertIn('<video class="clip"', option)
                    self.assertIn('loading="lazy"', option)
                language, country, _ = STORES[lang] if lang != "en" else ("en", "us", "USD")
                store = f"https://apps.apple.com/{country}/app/foot-size-check/id6789844290"
                url = f"{store}?pt=128728493&ct=g-child-foot-size-{lang}&mt=8"
                self.assertEqual([link for link in page.links if link.startswith("https://apps.apple.com/")], [url])
                self.assertIn(html.escape(url), option)
                graph = {node["@type"]: node for node in json.loads(page.json_ld_blocks[0])["@graph"]}
                self.assertEqual(graph["Article"]["mainEntityOfPage"], page.canonical)
                for kind in ("Article", "HowTo", "FAQPage"):
                    self.assertEqual(graph[kind]["inLanguage"], language)
                visible = html.unescape(re.sub(r"<[^>]+>", "", main))
                self.assertEqual(len(graph["HowTo"]["step"]), 5)
                for step in graph["HowTo"]["step"]:
                    self.assertIn(step["name"] + " " + step["text"], visible)
                for question in graph["FAQPage"]["mainEntity"]:
                    self.assertIn(question["name"], visible)
                    self.assertIn(question["acceptedAnswer"]["text"], visible)

    def test_clips_match_localized_assets_without_english_fallback(self):
        foot = ("foot-measure", {"en", "ja", "de", "es", "fr", "it", "pl"})
        table = ("ocr-table", {"en", "ja"})
        targets = {
            "apps/foot-size-check": foot, "guides/child-foot-size": foot,
            "guides/table-image-to-excel": table,
            "apps/ocr-copy": (None, set()),
            "guides/copy-text-from-image": (None, set()),
            "apps/undocam": (None, set()),
            "apps/slow-motion-speed-up-video": (None, set()),
        }
        for folder, (name, languages) in targets.items():
            base = ROOT / folder
            found = set()
            for path in base.rglob("index.html"):
                lang = "en" if path.parent == base else path.parent.name
                with self.subTest(folder=folder, lang=lang):
                    page = path.read_text()
                    if lang not in languages:
                        self.assertNotIn("<video", page)
                        self.assertNotIn("/assets/clip.js", page)
                        continue
                    found.add(lang)
                    self.assertEqual(page.count("<video"), 1)
                    self.assertEqual(page.count("/assets/clip.js?v="), 1)
                    stem = f"/assets/clips/{name}-{lang}"
                    for attr, suffix in (("data-src", ".mp4"), ("data-poster", ".jpg")):
                        self.assertIn(f'{attr}="{stem}{suffix}"', page)
                        self.assertTrue((ROOT / (stem + suffix).lstrip("/")).is_file())
                    if name == "foot-measure":
                        app = self.apps["foot-size-check"]
                        copy = app if lang == "en" else app["locales"][lang]
                        self.assertIn(gen.render_clip(copy["clip"], lang), page)
            self.assertEqual(found, languages)

    def test_video_plate_controls_and_regional_vocabulary(self):
        labels = {
            "pt-br": ("Adicionar Área", "Retângulo", "Seguir daqui"),
            "es": ("Añadir zona", "Rectángulo", "Seguir desde aquí"),
            "pl": ("Dodaj obszar", "Prostokąt", "Śledź od tego miejsca"),
            "it": ("Aggiungi area", "Rettangolo", "Segui da qui"),
            "fr": ("Ajouter une zone", "Rectangle", "Suivre à partir d’ici"),
            "de": ("Bereich hinzufügen", "Rechteck", "Ab hier verfolgen"),
        }
        for code, controls in labels.items():
            with self.subTest(code=code):
                page = (ROOT / "apps/blur-before-share" / code / "index.html").read_text()
                body = page.split("<main", 1)[1].split("</main>", 1)[0]
                self.assertRegex(body, r"[\s\S]*?".join(map(re.escape, controls)))
                if code == "es":
                    for word in ("matrícula", "placa", "patente"):
                        self.assertRegex(body.split('<section class="block faq">')[0], rf"\b{word}\b")

    def test_copy_and_visible_faq_match_structured_data(self):
        for slug, code, path in self.pages():
            with self.subTest(slug=slug, code=code):
                copy = self.apps[slug]["locales"][code]
                page = path.read_text()
                for key in ("overview", "target_users", "features", "how_to_use", "pricing", "privacy"):
                    self.assertTrue(copy[key])
                self.assertIn(f'<title>{html.escape(copy["page_title"])} | ZEC Apps</title>', page)
                labels = Labels(page).labels
                self.assertEqual([l.text for l in labels if l.kind == 'h1'], [copy["page_heading"]])
                self.assertEqual([l.text for l in labels if l.kind == 'summary' and 'faq' in l.context],
                                 [q['question'] for q in copy['faq']])
                tagline = re.search(r'<p class="tagline">(.*?)</p>', page).group(1)
                self.assertEqual(html.unescape(re.sub('<[^>]+>', '', tagline)), copy["tagline"])
                self.assertEqual(len(re.split(r'(?<=\.)\s+', copy["tagline"])), 3)
                self.assertIn(len(copy["faq"]), range(5, 9))
                graph = json.loads(validator.parse_page(path).json_ld_blocks[0])["@graph"]
                questions = next(node["mainEntity"] for node in graph if node["@type"] == "FAQPage")
                self.assertEqual([(q["name"], q["acceptedAnswer"]["text"]) for q in questions],
                                 [(q["question"], q["answer"]) for q in copy["faq"]])
                for q in copy["faq"]:
                    self.assertIn(f'<p>{html.escape(q["answer"])}</p>', page)
                if slug == "voicecopy-audio-to-text":
                    self.assertNotRegex(page.lower(), r'\b(?:clases?|lecciones?|lezion[ei]|sbobinare)\b')

    def test_reciprocal_alternates_store_and_discovery(self):
        for slug, code, path in self.pages():
            with self.subTest(slug=slug, code=code):
                lang, country, currency = STORES[code]
                rel = f"/apps/{slug}/{code}/"
                url = gen.SITE_ORIGIN + rel
                page = path.read_text()
                parsed = validator.parse_page(path)
                self.assertEqual(parsed.canonical, url)
                self.assertIn(f'<html lang="{lang}">', page)
                self.assertIn(f'<loc>{url}</loc>', self.sitemap)
                self.assertIn(url, self.llms)
                self.assertIn(rel, validator.parse_page(ROOT / "apps" / code / "index.html").links)
                links = alternates(page)
                self.assertIn((lang, url), links)
                self.assertIn(("x-default", f"{gen.SITE_ORIGIN}/apps/{slug}/"), links)
                for _, target in links:
                    other = ROOT / urlsplit(target).path.lstrip("/") / "index.html"
                    self.assertCountEqual(alternates(other.read_text()), links)
                    if target != url:
                        self.assertIn(urlsplit(target).path, parsed.links)
                store = [urlsplit(link) for link in parsed.links if link.startswith("https://apps.apple.com/")]
                self.assertEqual(len(store), 2)
                for link in store:
                    self.assertTrue(link.path.startswith(f"/{country}/app/"))
                    self.assertEqual(parse_qs(link.query)["ct"], [f'a-{self.apps[slug]["store_campaign"]}-{code}'])
                app = json.loads(parsed.json_ld_blocks[0])["@graph"][0]
                self.assertEqual(app["inLanguage"], lang)
                self.assertEqual(app["offers"]["priceCurrency"], currency)
                self.assertEqual(app["offers"]["price"], "0")
                self.assertNotIn("ct=", app["downloadUrl"])

    def test_local_controls_and_screenshots(self):
        for slug, code, path in self.pages():
            with self.subTest(slug=slug, code=code):
                strings = gen.ui_strings(code)
                page = path.read_text()
                controls = re.sub(r'<span class="(?:unit|phrase)">([^<]*)</span>', r'\1', page)
                self.assertEqual(gen.ui_strings("es").keys(), strings.keys())
                for key in ("features", "usage", "pricing", "privacy", "faq", "all_apps", "language",
                            "enlarge", "close", "previous", "next", "light", "dark", "support", "works"):
                    self.assertIn(html.escape(strings[key]), controls)
                self.assertNotRegex(page, r'aria-label="(?:Primary|Footer|Enlarge|Close|Next|Previous)"')
                images = re.findall(r'<figure class="shot"><a href="([^"]+)"', page)
                self.assertEqual(len(images), 5)
                for image in images:
                    self.assertTrue(image.startswith(f"/assets/apps/{slug}/screenshots/{code}/"))
                    self.assertTrue((ROOT / image.lstrip("/")).is_file())
                    self.assertIn(f'src="{image}"', page)

    def test_index_refresh_and_removal(self):
        app = {"trackId": "1", "slug": "sample", "trackName": "Sample"}
        locales = {lang: {"name": lang} for lang in ("pt-br", "it", "pl")}
        overrides = {"1": {"locales": locales}}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "index.html"
            path.write_text(gen.APPS_PAGE.read_text())
            with patch.object(gen, "APPS_PAGE", path), patch.object(gen, "CHANGED_PAGES", set()):
                gen.update_apps_index([app], overrides)
                first = path.read_text()
                gen.update_apps_index([app], overrides)
                self.assertEqual(first, path.read_text())
                for code in locales:
                    self.assertEqual(first.count(f'data-app-manual-locale="{code}"'), 2)
                    self.assertIn((STORES[code][0], gen.apps_index_url(code)), alternates(first))
                    locales[code] = {"screenshots": ["example.jpg"]}
                gen.update_apps_index([app], overrides)
                self.assertNotIn("data-app-manual-locale", path.read_text())

    def test_incomplete_gallery_does_not_mix_languages(self):
        app = {"slug": "sample", "trackName": "Sample", "screenshotUrls": ["https://example.com/us.jpg"]}
        with tempfile.TemporaryDirectory() as folder, patch.object(gen, "ROOT_DIR", Path(folder)):
            directory = Path(folder) / "assets/apps/sample/screenshots/pl"
            directory.mkdir(parents=True)
            (directory / "01.jpg").touch()
            self.assertEqual(gen.resolve_screenshots(app, {}, gen.BuildContext(), "pl"),
                             ["/assets/apps/sample/screenshots/pl/01.jpg"])
            self.assertEqual(gen.resolve_screenshots(app, {}, gen.BuildContext(), "it"), app["screenshotUrls"])
