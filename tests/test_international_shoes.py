"""Check the short examples, official charts and links to the measurement app."""
from pathlib import Path
import re
import unittest
import xml.etree.ElementTree as ET


GUIDES = Path(__file__).resolve().parents[1] / "guides"
SANDAL_GUIDES = ["birkenstock-size" + suffix for suffix in
                 ("", "/ja", "/es", "/pl", "/pt-br", "/zh-hant")]


def guide(path):
    return (GUIDES / path / "index.html").read_text(encoding="utf-8")


def chart(path):
    page = guide(path)
    table = ET.fromstring(re.search(r"<table .*?</table>", page, re.S)[0])
    return [(row[0].text, *(cell.text.replace(",", ".") for cell in row[1:]))
            for row in table.findall("tbody/tr")]


class AdultShoeGuidesTest(unittest.TestCase):
    def test_size_ads_follow_the_chart_in_matching_guides_only(self):
        expected = {
            "dr-martens-size/ja": "ja",
            "la-sportiva-size": "en-US",
            "international-shoe-sizes/ja": "ja",
            "international-shoe-sizes": "en-US",
        }
        found = set()
        for file in GUIDES.rglob("index.html"):
            page = file.read_text(encoding="utf-8")
            if "footsize-cm-" not in page:
                continue
            path = file.parent.relative_to(GUIDES).as_posix()
            with self.subTest(path=path):
                found.add(path)
                self.assertIn(path, expected)
                lang = expected[path]
                self.assertEqual(page.count("<video"), 1)
                self.assertEqual(page.count("/assets/clip.js?v="), 1)
                self.assertLess(page.index("</table>"), page.index('id="measure"'))
                block = page.split('id="measure"', 1)[1].split("</section>", 1)[0]
                self.assertIn("架空" if lang == "ja" else "fictional", block)
                self.assertLess(block.index('class="button primary"'), block.index("<video"))
                video = re.search(r'<video [^>]+>', block)[0]
                self.assertIn('class="clip portrait"', video)
                self.assertIn('width="1080" height="1920"', video)
                self.assertIn('muted autoplay loop playsinline controls preload="none" loading="lazy"', video)
                self.assertRegex(video, r'aria-label="[^"]+"')
                self.assertNotRegex(video, r'\s(?:src|poster)=')
                for attr, ext in (("data-src", "mp4"), ("data-poster", "jpg")):
                    asset = f"assets/clips/footsize-cm-{lang}.{ext}"
                    self.assertIn(f'{attr}="/{asset}"', video)
                    self.assertTrue((GUIDES.parent / asset).is_file())
        self.assertEqual(found, set(expected))

    def test_comparison_distinguishes_footbed_from_foot_length(self):
        for path, bed, foot in [
            ("international-shoe-sizes", "Footbed", "Foot"),
            ("international-shoe-sizes/ja", "中敷き", "足長"),
        ]:
            with self.subTest(path=path):
                self.assertEqual(chart(path), [
                    ("Birkenstock", "260", "7", "9", "40"),
                    ("Salomon", "250", "7", "8.5", "40 2/3"),
                    ("Cole Haan", "250", "5.5", "8", "38.5"),
                ])
                table = ET.fromstring(re.search(r"<table .*?</table>", guide(path), re.S)[0])
                labels = [row[1].findtext("small") for row in table.findall("tbody/tr")]
                self.assertEqual(labels, [bed, foot, foot])

    def test_sandal_footbeds_and_try_on_ranges(self):
        # Australian adult footbeds in mm, with the corresponding UK labels.
        # EU 50 has a different length for each width.
        sizes = [
            (35, 225, 85, 89, 2.5),
            (36, 230, 87, 91, 3.5),
            (37, 240, 89, 93, 4.5),
            (38, 245, 91, 95, 5),
            (39, 250, 93, 97, 5.5),
            (40, 260, 95, 99, 7),
            (41, 265, 97, 101, 7.5),
            (42, 270, 99, 102, 8),
            (43, 280, 101, 103, 9),
            (44, 285, 103, 107, 9.5),
            (45, 290, 105, 109, 10.5),
            (46, 300, 107, 113, 11.5),
            (47, 305, 109, 115, 12),
            (48, 310, 111, 117, 13),
            (49, 315, 113, 119, 14),
            (50, 320, 115, "—", 14.5),
            (50, 325, "—", 121, 14.5),
        ]
        expected = [
            (str(eu), str(bed), f"{bed - 10}–{bed - 5}", str(narrow), str(regular), str(uk))
            for eu, bed, narrow, regular, uk in sizes
        ]
        for path in SANDAL_GUIDES:
            with self.subTest(path=path):
                rows = chart(path)
                self.assertEqual(rows, expected)
                for foot, candidates in [(240, ["38", "39"]), (250, ["40"])]:
                    matches = []
                    for eu, _, span, *_ in rows:
                        low, high = map(int, span.split("–"))
                        if low <= foot <= high:
                            matches.append(eu)
                    self.assertEqual(matches, candidates)

    def test_birkenstock_advice_and_previews(self):
        for path in SANDAL_GUIDES + ["international-shoe-sizes", "international-shoe-sizes/ja"]:
            with self.subTest(path=path):
                page = guide(path)
                self.assertIn('href="https://birkenstock.com.au/sizing"', page)
                self.assertIn('"dateModified": "2026-12-31"', page)
                self.assertNotRegex(page, r"246[–〜-]250|251[–〜-]260")
                lead = page.split("</h1>", 1)[1].split("<h2>", 1)[0].split("<table", 1)[0]
                advice = [re.sub(r"<[^>]*>", "", lead).strip().replace("\n", " ")]
                if path in SANDAL_GUIDES:
                    for name in ('name="description"', 'property="og:description"'):
                        advice.append(re.search(name + r' content="([^"]+)"', page)[1])
                for text in advice:
                    self.assertRegex(text, r"5(?:[–〜]| a )10 ?mm.*24[.,]0 ?(?:cm|公分).*38.*39.*39")


class ShoeLabelGuidesTest(unittest.TestCase):
    def tables(self, path):
        page = guide(path)
        return [
            [tuple(" ".join(cell.itertext()) for cell in row)
             for row in ET.fromstring(table).findall("tbody/tr")]
            for table in re.findall(r"<table .*?</table>", page, re.S)
        ]

    def test_martens_keeps_regional_charts_separate(self):
        japan, us = self.tables("dr-martens-size")
        self.assertEqual([japan, us], self.tables("dr-martens-size/ja"))
        self.assertEqual(japan, [
            ("22", "3", "—"), ("23", "4", "—"), ("24", "5", "—"),
            ("25", "6", "6"), ("26", "7", "7"), ("27", "8", "8"),
            ("28", "9", "9"), ("29", "10", "10"), ("30", "11", "11"),
            ("31", "12", "12"),
        ])
        self.assertEqual(len(us), 15)
        self.assertIn(("6", "39", "7", "8"), us)
        self.assertEqual([r for r in us if "." in r[0]], [
            ("6.5", "40", "—", "8.5"), ("9.5", "44", "—", "11.5"),
        ])

    def test_sportiva_plus_signs_distinguish_eu_steps(self):
        example, rows = self.tables("la-sportiva-size")
        self.assertEqual([float(r[2]) for r in rows], [n / 2 for n in range(66, 101)])
        self.assertEqual(example, rows[15:19])
        self.assertIn(("8.5", "9.5", "41"), rows)
        self.assertEqual([r for r in rows if "+" in "".join(r)], [
            ("4.5+", "5.5+", "36.5"), ("6.5+", "7.5+", "39"),
            ("8.5+", "9.5+", "41.5"), ("10.5+", "11.5+", "44"),
            ("12.5+", "13.5+", "46.5"),
        ])

    def test_jp_labels_use_selected_salomon_orders(self):
        rows, = self.tables("japanese-shoe-size")
        self.assertEqual(rows, [
            ("23", "Women’s", "6", "37 1/3", "4.5"),
            ("24", "Women’s", "7", "38 2/3", "5.5"),
            ("24.5", "Women’s", "7.5", "39 1/3", "6"),
            ("24.5", "Men’s", "6.5", "39 1/3", "6"),
            ("26", "Men’s", "8", "41 1/3", "7.5"),
            ("27", "Men’s", "9", "42 2/3", "8.5"),
            ("28", "Men’s", "10", "44", "9.5"),
        ])
        article = guide("japanese-shoe-size")
        self.assertIn('href="https://salomon.jp/pages/sizing-charts"', article)
        self.assertIn("足長実寸", article)
        self.assertIn("注文サイズ", article)

    def test_overviews_keep_one_static_table(self):
        for path in ("international-shoe-sizes", "international-shoe-sizes/ja",
                     "japanese-shoe-size"):
            with self.subTest(path=path):
                article = guide(path)
                self.assertEqual(article.count("<table "), 1)
                self.assertNotRegex(article, r"<select|length-picker|shoe-(length|label)\.js")
                self.assertIn('id="measure"', article)
                self.assertIn('href="https://apps.apple.com/', article)

    def test_measurement_follows_first_brand_table(self):
        sitemap = (GUIDES.parent / "sitemap.xml").read_text(encoding="utf-8")
        markets = {"en": "us", "ja": "jp", "es": "es", "pl": "pl",
                   "pt-br": "br", "zh-hant": "tw"}
        for slug, languages in [
            ("birkenstock-size", markets),
            ("dr-martens-size", ("en", "ja")),
            ("la-sportiva-size", ("en",)),
        ]:
            for lang in languages:
                suffix = "" if lang == "en" else lang + "/"
                path = slug + "/" + suffix
                with self.subTest(path=path):
                    article = guide(path)
                    self.assertIn(f"/guides/{path}</loc>", sitemap)
                    self.assertIn(f'href="/apps/foot-size-check/{suffix}"', article)
                    after = article.split("</table>", 1)[1]
                    self.assertRegex(after, r'^\s*</div>\s*</section>\s*<section [^>]*id="measure">')
                    block = after.split("</section>", 2)[1]
                    self.assertIn("<h2>", block)
                    if lang == "ja":
                        for word in ("自分の足は何cm？", "紙", "真上", "長さ", "幅"):
                            self.assertIn(word, block)
                    self.assertEqual(article.count('class="button primary"'), 1)
                    self.assertEqual(article.count("https://apps.apple.com/"), 1)
                    self.assertIn(f'<a class="button primary" href="https://apps.apple.com/'
                                  f'{markets[lang]}/app/foot-size-check/id6789844290?'
                                  f'pt=128728493&amp;ct=g-{slug}-{lang}&amp;mt=8"', block)
                    self.assertEqual(article.count("<img "), 1)
                    src = re.search(r'<img src="([^"]+)"', block)[1]
                    app = GUIDES.parent / "apps/foot-size-check" / suffix / "index.html"
                    self.assertIn(f'<img src="{src}"', app.read_text(encoding="utf-8"))

    def test_label_guides_are_reachable_with_static_tables(self):
        sitemap = (GUIDES.parent / "sitemap.xml").read_text(encoding="utf-8")
        for path in ("dr-martens-size", "dr-martens-size/ja", "la-sportiva-size",
                     "japanese-shoe-size", "birkenstock-size", "birkenstock-size/ja"):
            with self.subTest(path=path):
                ja = path.endswith("/ja")
                suffix = "ja/" if ja else ""
                app = GUIDES.parent / "apps/foot-size-check" / suffix / "index.html"
                index = GUIDES / ("" if ja else "en") / "index.html"
                hub = GUIDES / "international-shoe-sizes" / suffix / "index.html"
                for source in (app, index, hub):
                    self.assertIn(f'href="/guides/{path}/"', source.read_text(encoding="utf-8"))
                self.assertIn(f"/guides/{path}/</loc>", sitemap)
                article = guide(path)
                self.assertIn("<tbody>", article.split("</section>", 1)[0])
                self.assertIn(f'href="/apps/foot-size-check/{suffix}"', article)
                self.assertIn(f'href="/guides/international-shoe-sizes/{suffix}"', article)
                self.assertIn('<ul class="sources">', article)
