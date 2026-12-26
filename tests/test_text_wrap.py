"""Regression tests for visible mobile text and the offline line model."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from text_wrap import PHRASES, render_label
from validate_wrap import Label, Labels, layout


class MobileWrapTests(unittest.TestCase):
    def test_study_buddy(self):
        text = "暗記・勉強タイマー Study Buddy"
        title = Labels(f"<h1>{render_label(text)}</h1>").labels[0]
        self.assertEqual(title.text, text)
        for width in (320, 360, 375, 390, 402, 430, 440):
            lines, issues = layout(title, width, "ja")
            self.assertEqual(lines, ["暗記・勉強タイマー", "Study Buddy"])
            self.assertFalse(issues)
        old = Label("h1", set(), 1, text)
        self.assertIn("ア", layout(old, 320, "ja", before=True)[1])

    def test_detection_without_balancing(self):
        for text, width, code in (
            ("漢字の切れ目を間違えない短文見出し", 320, "ア"),
            ("From photos Study Buddy", 320, "イ"),
            ("An extremely long text for us", 430, "ウ"),
            ("Start with the App Store", 320, "エ"),
            ("Results are limited to 100 MB", 430, "エ"),
            ("Kraftfahrzeughaftpflichtversicherung", 320, "オ"),
        ):
            with self.subTest(text=text):
                label = Label("h1", set(), 1, text)
                lang = {"ア": "ja", "オ": "de"}.get(code, "en")
                self.assertIn(code, layout(label, width, lang, balance=False)[1])

    def test_escaping_and_exact_text(self):
        for text in [*PHRASES, 'Study Buddy & "A" <img src=x>', "Apple Watch costs 15 €"]:
            markup = render_label(text)
            self.assertNotIn("<img", markup)
            label = Labels(f"<h2><a>{markup}</a></h2>").labels[0]
            self.assertEqual(label.text, text)

    def test_using_a_title_in_a_link_does_not_modify_its_breaks(self):
        name = "Study Buddy：背诵与专注计时"
        title = render_label(name)
        for _ in range(2):
            render_label(name + " — 从照片制作填空题。")
            self.assertEqual(render_label(name), title)
