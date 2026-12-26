"""Keep the visible shoe tables and the sizes used for filtering in sync."""
from collections import Counter
from pathlib import Path
import re
import unittest
import xml.etree.ElementTree as ET


GUIDES = Path(__file__).resolve().parents[1] / "guides"


def shoe_tables(topic):
    html = (GUIDES / f"child-shoe-{topic}/ja/index.html").read_text(encoding="utf-8")
    return [ET.fromstring(t) for t in re.findall(
        r'<table class="comparison-table shoe-table".*?</table>', html, re.S
    )]


def visible_sizes(cell):
    values = []
    for group in cell.findall("div"):
        label, *steps = [span.text for span in group.findall("span")]
        numbers = label.removesuffix("cm")
        if "〜" in numbers:
            start, stop = map(float, numbers.split("〜"))
            step = float(steps[0].removesuffix("cm刻み"))
            values.extend(i / 2 for i in range(int(start * 2), int(stop * 2) + 1, int(step * 2)))
        else:
            values.extend(map(float, numbers.split("・")))
    return values


def details(row):
    link = row.find("th/a")
    return ("".join(link.itertext()), "".join(row.find("td/span[@class='width']").itertext()),
            visible_sizes(row.findall("td")[1]))


class ShoeGuidesTest(unittest.TestCase):
    def test_displayed_sizes_match_filter_including_half_sizes(self):
        rows = [r for t in shoe_tables("sizes") for r in t.findall("tbody/tr")]
        self.assertEqual(len(rows), 118)
        self.assertEqual(len({(r.findtext("th/span"), details(r)[0]) for r in rows}), len(rows))
        for row in rows:
            name, width, shown = details(row)
            with self.subTest(model=name):
                self.assertTrue(width and shown)
                self.assertEqual(shown, sorted(set(shown)))
                self.assertEqual(shown, list(map(float, row.get("data-sizes").split())))
                self.assertRegex(row.find("th/a").get("href"), r"^https://[^?]+$")

    def test_formal_and_reference_models_stay_out_of_everyday_list(self):
        everyday, formal = shoe_tables("sizes")
        self.assertEqual([everyday.get("id"), formal.get("id")], ["shoes", "formal-shoes"])
        self.assertEqual({details(row)[0] for row in formal.findall("tbody/tr")},
                         {"瞬足 JC-202", "瞬足 JC-203"})
        for model in ("JC-202", "JC-203", "LC-854", "SSK1020", "60-9301-797",
                      "73-9305-683", "10-9323-686"):
            self.assertNotIn(model, "".join(everyday.itertext()))

    def test_brands_take_turns_within_width_groups(self):
        everyday, _ = shoe_tables("sizes")
        for group in everyday.findall("tbody"):
            brands = [row.findtext("th/span") for row in group.findall("tr")]
            remaining = Counter(brands)
            while remaining:
                cycle, brands = brands[:len(remaining)], brands[len(remaining):]
                self.assertCountEqual(cycle, remaining.keys())
                remaining -= Counter(cycle)

    def test_non_e_widths_and_missing_sizes(self):
        everyday, _ = shoe_tables("sizes")
        rows = [details(row) for row in everyday.findall("tbody/tr")]
        self.assertEqual(sum(w == "幅の表示なし" for _, w, _ in rows), 33)
        self.assertEqual([name for name, w, _ in rows if w == "W"], ["PV323"])
        self.assertEqual(next(s for name, _, s in rows if "KT-ESG3" in name), [13, 13.5, 14.5])
        vans = [s for name, _, s in rows if name.startswith("VN000")]
        self.assertEqual(vans, [[16.5, 17.5, 18.5, 19, 20, 21]] * 4)

    def test_width_examples_match_catalog(self):
        table, _ = shoe_tables("sizes")
        catalog = {(row.find("th/a").get("href"), details(row)[0]): details(row)
                   for row in table.findall("tbody/tr")}
        groups = shoe_tables("width")
        self.assertEqual({t.findtext("caption") for t in groups}, {"幅広め", "ふつう", "細め"})
        for group in groups:
            rows = group.findall("tbody/tr")
            self.assertTrue(rows)
            for row in rows:
                item = details(row)
                self.assertEqual(item, catalog[(row.find("th/a").get("href"), item[0])])
