"""Keep the adult length lookup usable without scripts and consistent across languages."""
from pathlib import Path
import re
import unittest
import xml.etree.ElementTree as ET


GUIDES = Path(__file__).resolve().parents[1] / "guides"


def chart(path):
    page = (GUIDES / path / "index.html").read_text(encoding="utf-8")
    table = ET.fromstring(re.search(r"<table .*?</table>", page, re.S)[0])
    return [(row[0].text, *(cell.text.replace(",", ".") for cell in row[1:]))
            for row in table.findall("tbody/tr")]


class AdultShoeGuidesTest(unittest.TestCase):
    def test_comparison_uses_measured_lengths(self):
        rows = chart("international-shoe-sizes")
        self.assertEqual(rows, chart("international-shoe-sizes/ja"))
        self.assertEqual(len(rows), 78)
        self.assertEqual([row for row in rows if row[1] in ("250", "246–250")], [
            ("Birkenstock", "246–250", "5.5", "—", "39"),
            ("Tricker’s", "250", "7", "8.5", "41"),
            ("Cole Haan", "250", "5.5", "8", "38.5"),
            ("Cole Haan", "250", "6.5", "7.5", "40.5"),
            ("Loake", "250", "6", "—", "40"),
        ])
        self.assertIn(("Cole Haan", "315", "—", "15", "48"), rows)

    def test_sandal_ranges_and_widths(self):
        rows = chart("birkenstock-size")
        for lang in ("ja", "zh-hant", "pt-br", "es", "pl"):
            self.assertEqual(rows, chart("birkenstock-size/" + lang))
        self.assertEqual(rows[4:6], [
            ("246–250", "39", "5.5", "88–93", "94–102"),
            ("251–260", "40", "7", "90–95", "96–104"),
        ])
        lengths = []
        for length, _, _, narrow, regular in rows:
            low, high = map(int, length.split("–"))
            lengths.extend(range(low, high + 1))
            self.assertEqual(int(narrow.split("–")[1]) + 1, int(regular.split("–")[0]))
        self.assertEqual(lengths, list(range(221, 326)))
        self.assertEqual([(length, uk, eu) for length, eu, uk, _, _ in rows],
                         [(length, uk, eu) for name, length, uk, _, eu
                          in chart("international-shoe-sizes") if name == "Birkenstock"])

    def test_fit_four_preserves_both_jp_25_rows(self):
        rows = chart("trickers-size/ja")
        self.assertEqual([row for row in rows if row[2] == "25"], [
            ("246", "6.5", "25", "91", "40"),
            ("250", "7", "25", "93", "41"),
        ])
        self.assertEqual([(length, uk, eu) for length, uk, _, _, eu in rows],
                         [(length, uk, eu) for name, length, uk, _, eu
                          in chart("international-shoe-sizes") if name == "Tricker’s"])


class ShoeLabelGuidesTest(unittest.TestCase):
    def tables(self, path):
        page = (GUIDES / path / "index.html").read_text(encoding="utf-8")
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

    def test_jp_labels_keep_separate_charts_and_duplicate_sizes(self):
        rows, = self.tables("japanese-shoe-size")
        self.assertEqual(len(rows), 85)
        self.assertEqual(sorted({float(r[0]) for r in rows}), [n / 2 for n in range(44, 63)])
        self.assertEqual([r[1:] for r in rows if r[0] == "24.5"], [
            ("Salomon Women’s", "7.5", "39 1/3", "6"),
            ("Merrell Women’s", "7.5", "38", "5"),
            ("Nike Women’s", "7.5", "38.5", "5"),
            ("Salomon Men’s", "6.5", "39 1/3", "6"),
            ("Nike Men’s", "6.5", "39", "6"),
        ])
        self.assertEqual([r[2] for r in rows if r[:2] == ("24", "Nike Men’s")],
                         ["5.5", "6"])

    def test_label_guides_are_reachable_with_static_tables(self):
        sitemap = (GUIDES.parent / "sitemap.xml").read_text(encoding="utf-8")
        for path in ("dr-martens-size", "dr-martens-size/ja", "la-sportiva-size",
                     "japanese-shoe-size"):
            with self.subTest(path=path):
                ja = path.endswith("/ja")
                suffix = "ja/" if ja else ""
                app = GUIDES.parent / "apps/foot-size-check" / suffix / "index.html"
                index = GUIDES / ("" if ja else "en") / "index.html"
                hub = GUIDES / "international-shoe-sizes" / suffix / "index.html"
                for source in (app, index, hub):
                    self.assertIn(f'href="/guides/{path}/"', source.read_text(encoding="utf-8"))
                self.assertIn(f"/guides/{path}/</loc>", sitemap)
                article = (GUIDES / path / "index.html").read_text(encoding="utf-8")
                self.assertIn("<tbody>", article.split("</section>", 1)[0])
                self.assertIn(f'href="/apps/foot-size-check/{suffix}"', article)
                self.assertIn(f'href="/guides/international-shoe-sizes/{suffix}"', article)
                self.assertIn('<ul class="sources">', article)
                self.assertNotIn("<img", article)
