"""Offline fixture coverage for SITE-WHY-1 (stdlib unittest only)."""
from __future__ import annotations

import hashlib
import html
import json
import re
import sys
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import update_apps_page as gen
import validate_apps_pages as validator

FIXTURES = Path(__file__).parent / 'fixtures'


def load_fixture(name):
    return json.loads((FIXTURES / name).read_text())


def legacy_overrides():
    overrides = load_fixture('app-details-why-compare.json')
    for value in overrides.values():
        for key in gen.OPTIONAL_DETAIL_FIELDS:
            value.pop(key, None)
        value['locales'] = {code: loc for code, loc in value.get('locales', {}).items() if code == 'ja'}
        for loc in value['locales'].values():
            for key in gen.OPTIONAL_DETAIL_FIELDS:
                loc.pop(key, None)
    return overrides


class AppPageTests(unittest.TestCase):
    def setUp(self):
        self.apps = load_fixture('apps-why-compare.json')
        self.overrides = load_fixture('app-details-why-compare.json')
        self.ctx = gen.BuildContext(strict=True)
        gen.APP_CATEGORY_CACHE.clear()
        gen.RELATED_BY_CATEGORY.clear()
        gen.CHANGED_PAGES.clear()

    def render(self, locale='en'):
        return gen.render_detail_page(self.apps[0], self.overrides, self.ctx, locale)

    def test_screenshot_links_keep_large_images_out_of_src(self):
        base = 'https://is1-ssl.mzstatic.com/image/thumb/app/'
        small = base + '320x480bb.jpg'
        large = base + '1290x2796bb.jpg'
        self.assertEqual(gen.large_screenshot_url(base + '480x320bb.png?v=1'), base + '2796x1290bb.png?v=1')
        for url in ('/assets/320x480bb.jpg', 'https://example.org/320x480bb.jpg', base + 'other.jpg'):
            self.assertEqual(gen.large_screenshot_url(url), url)
        for locale in gen.LANGUAGE_NAMES:
            with self.subTest(locale=locale):
                strip = gen.render_screenshot_strip([small], 'A & B', locale)
                self.assertIn(f'href="{large}"', strip)
                self.assertIn(f'src="{small}"', strip)
                self.assertIn(f'srcset="{base}320x480bb.webp"', strip)
                self.assertNotIn(f'src="{large}"', strip)
                self.assertIn('loading="lazy"', strip)
                self.assertRegex(strip, r'<script src="/assets/shots\.js\?v=\d{8}[a-z]" defer></script>')
                for key in ('enlarge', 'close', 'previous', 'next'):
                    self.assertIn(f'aria-label="{gen.UI_STRINGS[locale][key]}', strip)
        self.assertEqual(gen.render_screenshot_strip([], 'Test', 'ja'), '')
        self.assertIn('360x480bb.webp?v=1', gen.small_picture(base + '360x480bb.jpg?v=1', '<img>'))
        for url in ('/assets/320x480bb.jpg', 'https://notmzstatic.com/320x480bb.jpg', base + '512x512bb.jpg'):
            self.assertEqual(gen.small_picture(url, '<img>'), '<img>')

    def test_japanese_download_price_matches_the_linked_storefront(self):
        for us, jp, formatted, label in [
            (2, 0, '無料', 'App Store　無料で始める'),
            (0, 250, '¥250', 'App Store　¥250'),
            (0, None, '無料', 'App Storeで価格を確認'),
            (0, '', '', 'App Storeで価格を確認'),
            (0, 250, None, 'App Storeで価格を確認'),
        ]:
            with self.subTest(us=us, jp=jp, formatted=formatted):
                app = dict(self.apps[0], price=us, priceJa=jp, formattedPriceJa=formatted)
                page = gen.render_detail_page(app, self.overrides, self.ctx, 'ja')
                card = gen.render_app_mini_card(app, self.overrides, 'ja')
                for markup in (card, page):
                    self.assertIn(f'>{label}</a>', markup)
                self.assertNotIn('ダウンロード無料', gen.fact_chips(app, 'ja', []))
                data = gen.json_ld(app, {'name': 'Test', 'meta_description': 'Test', 'faq': []}, 'ja')
                offer = json.loads(data)['@graph'][0].get('offers')
                if jp in (None, ''):
                    self.assertIsNone(offer)
                else:
                    self.assertEqual(offer['price'], str(jp))

    def test_store_release_does_not_fall_back_to_a_different_country_or_build_date(self):
        app = dict(self.apps[0], versionJa='2.0', currentVersionReleaseDateJa='2026-12-21T16:37:00Z')
        page = gen.render_detail_page(app, self.overrides, self.ctx, 'ja')
        self.assertIn('"softwareVersion": "2.0"', page)
        self.assertIn('"dateModified": "2026-12-21"', page)
        self.assertIn('最終更新日: 2026-12-21', page)
        self.assertEqual(gen.release_info(app, 'en'), ('1.0', '2026-11-18'))
        for date in (None, 'bad'):
            app = dict(self.apps[0], currentVersionReleaseDateJa=date)
            page = gen.render_detail_page(app, self.overrides, self.ctx, 'ja')
            for text in ('softwareVersion', 'dateModified', '最終更新日'):
                self.assertNotIn(text, page)

    def test_directory_keeps_each_app_once_including_unassigned_and_english_only(self):
        slugs = [slug for _, _, group in gen.JA_PURPOSES for slug in group]
        self.assertEqual(len(set(slugs)), len(slugs))
        apps = self.apps + [dict(self.apps[0], slug='new', trackId='9', trackName='New')]
        with patch('sys.stderr') as err:
            directory = gen.render_ja_directory(apps, self.overrides)
        self.assertIn('new', str(err.write.call_args_list))
        self.assertIn('href="/apps/new/" hreflang="en"', directory)
        self.assertIn('<span lang="en">New</span><span class="phrase">（英語）</span>', directory)
        self.assertEqual(directory.count('class="app-mini-card"'), len(apps))
        self.assertEqual(directory.count('href="https://apps.apple.com/jp/'), len(apps))
        targets = re.findall(r'href="#([^"]+)"', directory)
        self.assertEqual(targets, re.findall(r'<h2 id="([^"]+)" tabindex="-1">', directory))
        self.assertIn('media', targets)

    def test_sections_order_localization_and_escaping(self):
        for locale in ('en', 'ja', 'es', 'de', 'fr'):
            with self.subTest(locale=locale):
                page = re.sub(r'<span class="(?:phrase|unit)">([^<]*)</span>', r'\1', self.render(locale))
                strings = gen.ui_strings(locale)
                headings = ['why', 'features', 'usage', 'comparison', 'suitability', 'pricing', 'privacy', 'faq']
                positions = [page.index('>' + html.escape(strings[key]) + '</h2>') for key in headings]
                self.assertEqual(positions, sorted(positions))
                self.assertNotIn('>' + html.escape(strings['overview']) + '</h2>', page)
                self.assertLess(page.index('class="shots"'), positions[0])
                self.assertIn('<time datetime="2026-11-18">', page)
                self.assertIn('<table class="comparison-table"', page)
                for key in ('best_for', 'not_for'):
                    self.assertIn(html.escape(strings[key]) + '</h3>', page)
                if locale in gen.MANUAL_LOCALES:
                    self.assertIn(f'https://apps.apple.com/{locale}/app/', page)
        self.assertIn('2026年11月18日時点の情報', self.render('ja'))
        self.overrides['6780724192']['comparison']['rows'][0]['option'] = '<script>alert("x")</script>'
        self.assertIn('&lt;script&gt;', self.render())
        self.assertNotIn('<script>alert(', self.render())
        self.assertEqual(self.ctx.warnings, [])

    def test_no_new_fields_preserves_legacy_html(self):
        # Snapshots include static phrase markup and the language menu.
        overrides = legacy_overrides()
        expected = load_fixture('app-detail-legacy-sha256.json')
        for app in self.apps:
            for locale in gen.app_locales(app, overrides):
                page = gen.render_detail_page(app, overrides, self.ctx, locale)
                # The asset version changes with every CSS/JS edit; everything else stays pinned.
                pinned = re.sub(r'\?v=\d{8}[a-z]', '?v=20261223a', page)
                self.assertEqual(hashlib.sha256(pinned.encode()).hexdigest(), expected[app['slug'] + '/' + locale])
                self.assertNotIn('id="why-heading"', page)
                self.assertNotIn('class="comparison-table"', page)
                self.assertNotIn('id="suitability-heading"', page)

    def test_optional_fields_are_independent_and_not_inherited(self):
        full = self.overrides['6780724192']
        for key in gen.OPTIONAL_DETAIL_FIELDS:
            candidate = legacy_overrides()
            candidate['6780724192'][key] = full[key]
            content = gen.detail_content(self.apps[0], candidate, self.ctx)
            self.assertTrue(content[key])
            localized = gen.detail_content(self.apps[0], candidate, self.ctx, 'ja')
            self.assertFalse(localized[key])
            for other in gen.OPTIONAL_DETAIL_FIELDS - {key}:
                self.assertFalse(content[other])
            gen.render_detail_page(self.apps[0], candidate, self.ctx)

    def test_nested_validation(self):
        gen.validate_overrides(self.overrides, self.ctx)
        self.assertEqual(self.ctx.warnings, [])
        cases = [
            ('why', 'text'), ('why', [5]), ('best_for', {}), ('not_for', [False]),
            ('comparison', []),
            *[('comparison', {**self.overrides['6780724192']['comparison'], key: value}) for key, value in (
                ('intro', 5), ('summary', None), ('checked_on', 5), ('checked_on', '2026-02-30'),
                ('checked_on', '2026-1-01'), ('rows', {}), ('rows', ['bad']),
                ('rows', [{'option': 3, 'kind': 'unknown', 'good_at': [], 'trade_off': False}]),
            )],
        ]
        for key, value in cases:
            for locale in ('en', 'ja', 'es'):
                with self.subTest(key=key, value=value, locale=locale):
                    obj = {key: value}
                    ctx = gen.BuildContext()
                    gen.validate_overrides({'id': obj if locale == 'en' else {'locales': {locale: obj}}}, ctx)
                    self.assertTrue(ctx.warnings)
                    self.assertIn(key, ' '.join(ctx.warnings))

    def test_light_card_uses_only_its_own_local_summary(self):
        listing = '사진을 공유하기 전에 내용을 확인하세요.'
        app = dict(self.apps[0], l10n={'ko': {'trackName': '사진', 'description': listing}})
        override = self.overrides['6780724192']
        override['short_description'] = 'English summary'
        self.assertEqual(gen.render_app_mini_card(app, self.overrides, 'ko').count(listing), 2)
        summary = '사진을 올리기 전에 확인하세요.'
        override['locales']['ko'] = {'short_description': summary}
        card = gen.render_app_mini_card(app, self.overrides, 'ko')
        self.assertEqual(card.count(summary), 2)
        self.assertNotIn(listing, card)

    def test_locales_require_content_and_light_locales_still_work(self):
        self.assertEqual(gen.app_locales(self.apps[1], self.overrides), ['en'])
        self.assertEqual(gen.app_locales(self.apps[2], self.overrides), ['en'])
        self.assertEqual(set(gen.app_locales(self.apps[0], self.overrides)), {'en', 'ja', 'es', 'de', 'fr'})
        self.apps[2]['l10n'] = {'ko': {'trackName': '공유 전 흐림', 'description': '사진을 공유하기 전에 내용을 확인하세요.'}}
        self.assertEqual(gen.app_locales(self.apps[2], self.overrides), ['en', 'ko'])
        self.assertIn('공유 전 흐림', gen.render_light_detail_page(self.apps[2], self.overrides, 'ko'))
        self.assertEqual(set(gen.site_locales(self.overrides)), {'ja', 'es', 'de', 'fr'})

    def test_japan_only_until_us_release(self):
        common = dict(kind='software', artistId=gen.DEVELOPER_ID, artistName=gen.DEVELOPER_NAME)
        shared, local, other = [dict(app, **common) for app in self.apps]
        local['description'] = '日本のストアに掲載された説明です。'
        us = {'results': [shared]}
        jp = {'results': [local, dict(shared, trackName='日本語名'), other, dict(other, trackId=5, artistId='other')]}
        self.overrides[local['trackId']]['locales']['es'] = {'name': 'Prueba'}
        with tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
            root = Path(directory)
            stack.enter_context(patch.object(gen, 'APPS_DIR', root))
            stack.enter_context(patch.object(gen, 'LLMS_TXT', root / 'llms.txt'))
            stack.enter_context(patch.object(gen, 'attach_localized_listings'))
            stack.enter_context(patch.object(gen, 'fetch_lookup_payload', side_effect=[us, jp, us, jp]))
            apps = gen.assign_slugs(gen.fetch_apps(offline=True), self.overrides, self.ctx)
            self.assertEqual([a['trackName'] for a in apps], [a['trackName'] for a in self.apps])
            self.assertEqual([a.get('jpOnly', False) for a in apps], [False, True, True])
            self.assertEqual(gen.app_locales(apps[1], self.overrides), ['ja'])
            urls = gen.write_detail_pages(apps, self.overrides, self.ctx)
            gen.write_category_pages(apps, self.overrides, self.ctx, ['en', 'ja', 'es'])
            gen.write_locale_indexes(apps, self.overrides, ['en', 'ja', 'es'])
            gen.write_llms(apps, self.overrides)
            target = '/apps/foot-size-check/ja/'
            self.assertIn(gen.SITE_ORIGIN + target, urls)
            self.assertNotIn(gen.page_url(apps[1]), urls)
            redirect = validator.parse_page(root / 'foot-size-check/index.html')
            self.assertTrue(redirect.noindex)
            self.assertEqual(redirect.canonical, gen.SITE_ORIGIN + target)
            self.assertEqual(redirect.refresh, '0; url=' + target)
            self.assertIn(target, redirect.links)
            self.assertFalse(redirect.hreflang_seen)
            self.assertFalse(validator.parse_page(root / 'foot-size-check/ja/index.html').hreflang_seen)
            self.assertIn(local['description'], (root / 'foot-size-check/ja/index.html').read_text())
            self.assertFalse((root / 'foot-size-check/es').exists())
            for folder in ('ja', 'productivity/ja'):
                self.assertIn(target, (root / folder / 'index.html').read_text())
            for folder in ('es', 'productivity', 'productivity/es', 'ocr-copy'):
                self.assertNotIn('foot-size-check', (root / folder / 'index.html').read_text())
            self.assertNotIn('foot-size-check', gen.render_cards(apps, self.overrides))
            self.assertNotIn('foot-size-check', gen.LLMS_TXT.read_text())

            us['results'].append(dict(local, trackName='US release'))
            apps = gen.assign_slugs(gen.fetch_apps(offline=True), self.overrides, self.ctx)
            self.assertNotIn('jpOnly', apps[1])
            self.assertIn('US release', gen.render_cards(apps, self.overrides))
            self.assertIn(gen.page_url(apps[1]), gen.write_detail_pages(apps, self.overrides, self.ctx))
            self.assertFalse(validator.parse_page(root / 'foot-size-check/index.html').noindex)
            self.assertTrue((root / 'foot-size-check/es/index.html').exists())

    def test_generation_hreflang_sitemap_indexes_and_cleanup(self):
        with tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
            root = Path(directory)
            for name, relative in {
                'ROOT_DIR': '.', 'APPS_DIR': 'apps', 'APPS_PAGE': 'apps/index.html',
                'SITEMAP_XML': 'sitemap.xml', 'LLMS_TXT': 'llms.txt',
            }.items():
                stack.enter_context(patch.object(gen, name, root / relative))
            gen.APPS_DIR.mkdir()
            gen.APPS_PAGE.write_text((ROOT / 'apps/index.html').read_text())
            locales = ['en'] + gen.site_locales(self.overrides)
            gen.update_apps_index(self.apps, self.overrides)
            urls = gen.write_detail_pages(self.apps, self.overrides, self.ctx)
            urls += gen.write_category_pages(self.apps, self.overrides, self.ctx, locales)
            urls += gen.write_locale_indexes(self.apps, self.overrides, locales)
            gen.write_sitemap(urls)
            gen.write_llms(self.apps, self.overrides)
            for code in ('es', 'de', 'fr'):
                self.assertTrue((root / f'apps/ocr-copy/{code}/index.html').exists())
                self.assertFalse((root / f'apps/foot-size-check/{code}').exists())
                self.assertFalse((root / f'apps/blur-before-share/{code}').exists())
                self.assertFalse((root / f'apps/family/{code}').exists())
                for relative in (f'apps/{code}', f'apps/productivity/{code}'):
                    page = (root / relative / 'index.html').read_text()
                    self.assertIn(f'/apps/ocr-copy/{code}/', page)
                    self.assertNotIn('Foot Size Check', page)
                    self.assertNotIn('Blur Before Share', page)
                for relative in ('apps', 'apps/ocr-copy', 'apps/productivity'):
                    page = (root / relative / 'index.html').read_text()
                    self.assertIn(f'hreflang="{code}"', page)
                    self.assertIn(f'href="/{relative}/{code}/"', page)
                self.assertIn(f'https://zec-inc.jp/apps/ocr-copy/{code}/', gen.SITEMAP_XML.read_text())
                self.assertNotIn(f'https://zec-inc.jp/apps/foot-size-check/{code}/', gen.SITEMAP_XML.read_text())
            errors = []
            with patch.object(validator, 'SITEMAP_XML', gen.SITEMAP_XML):
                validator.validate_sitemap(set(urls), errors)
            self.assertEqual(errors, [])
            for path in root.rglob('*.html'):
                validator.validate_json_ld(path, validator.parse_page(path), errors)
            self.assertEqual(errors, [])
            llms = gen.LLMS_TXT.read_text()
            self.assertIn('Copy text from a photo. Copy printed text without retyping it.', llms)
            self.assertNotIn('This second sentence', llms)
            # Removed/empty translations must remove pages and alternate links too.
            self.overrides['6780724192']['locales'] = {}
            locales = ['en'] + gen.site_locales(self.overrides)
            gen.update_apps_index(self.apps, self.overrides)
            urls = gen.write_detail_pages(self.apps, self.overrides, self.ctx)
            urls += gen.write_category_pages(self.apps, self.overrides, self.ctx, locales)
            urls += gen.write_locale_indexes(self.apps, self.overrides, locales)
            gen.write_sitemap(urls)
            for code in ('es', 'de', 'fr'):
                self.assertFalse((root / f'apps/{code}').exists())
                self.assertFalse((root / f'apps/ocr-copy/{code}').exists())
                self.assertFalse((root / f'apps/productivity/{code}').exists())
                self.assertNotIn(f'hreflang="{code}"', gen.APPS_PAGE.read_text())
                self.assertNotIn(f'/ocr-copy/{code}/', gen.SITEMAP_XML.read_text())
            self.assertEqual(self.ctx.warnings, [])

    def test_llms_truncates_why_like_existing_summaries(self):
        self.overrides['6780724192']['why'] = ['A ' + 'long reason ' * 30 + '. Second sentence.']
        with tempfile.TemporaryDirectory() as directory, patch.object(gen, 'LLMS_TXT', Path(directory) / 'llms.txt'):
            gen.write_llms(self.apps, self.overrides)
            text = gen.LLMS_TXT.read_text()
            self.assertIn(gen.truncate_text('A ' + 'long reason ' * 30 + '.', 110), text)
            self.assertNotIn('Second sentence', text)


if __name__ == '__main__':
    unittest.main()
