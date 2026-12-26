"""Regression tests for snapshot CI, localized SEO, and store-name drift."""
import html
import json
import sys
import tempfile
import unittest
import urllib.error
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import update_apps_page as gen
import check_overrides_drift as drift
from validate_apps_pages import PageParser
from validate_wrap import Labels


class SeoGenerationTests(unittest.TestCase):
    def test_application_categories_and_no_organization(self):
        content = {'name': 'Test', 'meta_description': 'Description', 'faq': []}
        for genre, expected in [('Utilities', 'UtilitiesApplication'), ('Education', 'EducationalApplication'),
                                ('Photo & Video', 'MultimediaApplication'), ('Health & Fitness', 'HealthApplication'),
                                ('Productivity', 'UtilitiesApplication'), ('Games', 'GameApplication'),
                                ('Future Genre', None), ('', None)]:
            with self.subTest(genre=genre):
                app = {'slug': 'test', 'primaryGenreName': genre}
                data = gen.json_ld(app, content, 'en')
                node = json.loads(data)['@graph'][0]
                self.assertEqual(node.get('applicationCategory'), expected)
                self.assertNotIn('Organization', data)
                self.assertNotIn('publisher', node)

    def test_guide_section_follows_faq_and_never_inherits_english(self):
        app = {'trackId': '1', 'slug': 'test', 'trackName': 'Test'}
        overrides = {'1': {'guides': [{'url': '/guides/test/', 'title': 'Guide & tips'},
                                      {'url': '/guides/test-2/', 'title': 'Second guide'}],
                           'page_title': 'Test - Measure feet',
                           'locales': {'ja': {'name': 'テスト'}}}}
        page = gen.render_detail_page(app, overrides, gen.BuildContext())
        self.assertRegex(page, r'</details>\s*</section>\s*<section class="block app-guide"')
        self.assertIn('<h2 id="guide-heading">Guides</h2>', page)
        self.assertRegex(page, r'<li><a href="/guides/test/">Guide &amp; tips</a></li>\s*<li><a href="/guides/test-2/">Second guide</a></li>')
        self.assertIn('<a class="button" href="/guides/test/">Guide &amp; tips</a>', page)  # hero: first guide only
        self.assertNotIn('<a class="button" href="/guides/test-2/">', page)
        ja = gen.render_detail_page(app, overrides, gen.BuildContext(), 'ja')
        self.assertNotIn('app-guide', ja)
        self.assertNotIn('/guides/test/', ja)
        self.assertIn('<title>テスト | ZEC Apps</title>', ja)
        overrides['1']['locales']['ja']['guides'] = [{'url': '/guides/test/ja/', 'title': '使い方'}]
        ja = gen.render_detail_page(app, overrides, gen.BuildContext(), 'ja')
        self.assertIn('<h2 id="guide-heading">使い方のガイド</h2>', ja)
        self.assertIn('<li><a href="/guides/test/ja/">使い方</a></li>', ja)
        self.assertNotIn('/guides/test-2/', ja)
        self.assertNotIn('app-guide', gen.render_detail_page(app, {}, gen.BuildContext()))

    def test_legacy_guide_url_is_first_guide_and_not_duplicated(self):
        app = {'trackId': '1', 'slug': 'test', 'trackName': 'Test'}
        overrides = {'1': {'guide_url': '/guides/old/', 'guide_title': 'Old guide',
                           'guides': [{'url': '/guides/old/', 'title': 'Dup'}, {'url': '/guides/new/', 'title': 'New guide'}]}}
        self.assertEqual(gen.app_guides(app, overrides, 'en'),
                         [{'url': '/guides/old/', 'title': 'Old guide'}, {'url': '/guides/new/', 'title': 'New guide'}])
        self.assertEqual(gen.app_guides(app, overrides, 'ja'), [])
        ctx = gen.BuildContext()
        gen.validate_overrides({'1': {'guides': [{'url': '/g/'}], 'guide_url': 3}}, ctx)
        self.assertEqual(len(ctx.warnings), 2)

    def test_light_locale_page_lists_guides_from_override_without_creating_pages(self):
        app = {'trackId': '1', 'slug': 'test', 'trackName': 'Test',
               'l10n': {'ko': {'trackName': '테스트', 'description': '사진에서 글자를 복사합니다.', 'screenshotUrls': []}}}
        overrides = {'1': {'locales': {'ko': {'guides': [{'url': '/guides/test/ko/', 'title': '가이드'}]},
                                       'zh-hant': {'guides': [{'url': '/guides/test/zh-hant/', 'title': '指南'}]}}}}
        self.assertEqual(gen.app_locales(app, overrides), ['en', 'ko'])  # zh-hant: no storefront listing, no page
        self.assertEqual(gen.site_locales(overrides), [])
        ko = gen.render_light_detail_page(app, overrides, 'ko')
        self.assertIn('<h2 id="guide-heading">사용 가이드</h2>', ko)
        self.assertIn('<li><a href="/guides/test/ko/">가이드</a></li>', ko)
        self.assertIn('<h1>테스트</h1>', ko)
        self.assertNotIn('app-guide', gen.render_light_detail_page({**app, 'trackId': '2'}, overrides, 'ko'))

    def test_light_copy_is_local_and_keeps_store_name(self):
        app = {'trackId': '1', 'slug': 'test', 'trackName': 'Test',
               'l10n': {'ko': {'trackName': '테스트', 'description': '스토어 설명'}}}
        overrides = {'1': {'page_heading': 'English only', 'locales': {'ko': {}}}}
        original = gen.render_light_detail_page(app, overrides, 'ko')
        self.assertIn('<h1>테스트</h1>', original)
        self.assertIn('스토어 설명', original)
        overrides['1']['locales']['ko'].update(
            page_title='테스트 앱', page_heading='테스트 사용법', tagline='앱 소개',
            meta_description='측정 방법', overview=['사용 방법'])
        page = gen.render_light_detail_page(app, overrides, 'ko')
        self.assertIn('<title>테스트 앱 | ZEC Apps</title>', page)
        self.assertIn('<h1>테스트 사용법</h1>', page)
        self.assertIn('<p class="tagline">앱 소개</p>', page)
        self.assertIn('<p class="lead-para">사용 방법</p>', page)
        self.assertIn('name="description" content="측정 방법"', page)
        self.assertNotIn('스토어 설명', page)
        self.assertEqual(gen.display_name(app, overrides, 'ko'), '테스트')

    def test_campaign_is_limited_to_both_editorial_detail_buttons(self):
        app = {'trackId': '1', 'slug': 'test', 'trackName': 'Test',
               'trackViewUrl': 'https://apps.apple.com/us/app/test/id1?uo=4'}
        base = {'store_campaign': 'test', 'locales': {'ja': {'name': 'テスト'}}}
        for locale, country in [('ja', 'jp'), ('en', 'us'), ('pt-br', 'br'), ('pl', 'pl'),
                                ('it', 'it'), ('es', 'es'), ('fr', 'fr'), ('de', 'de')]:
            page = gen.render_detail_page(app, {'1': base}, gen.BuildContext(), locale)
            url = f'https://apps.apple.com/{country}/app/test/id1?pt=128728493&amp;ct=a-test-{locale}&amp;mt=8'
            self.assertEqual(page.count(f'href="{url}"'), 2)
            self.assertEqual(page.count('ct=a-'), 2)
            self.assertNotIn('ct=a-', gen.render_app_mini_card(app, {'1': base}, locale))
        self.assertEqual(gen.detail_store_url(app, base, 'ko'), gen.app_store_url(app, 'ko'))
        ctx = gen.BuildContext()
        gen.validate_overrides({'1': {'store_campaign': 'x' * 36}}, ctx)
        self.assertTrue(any('store_campaign' in w for w in ctx.warnings))

    def test_detail_links_include_localized_name_and_purpose(self):
        app = {'trackId': '1', 'slug': 'test', 'trackName': 'Test & App',
               'l10n': {'ko': {'trackName': '테스트', 'description': '사진과 스크린샷에서 글자를 복사합니다.'}}}
        overrides = {'1': {'short_description': 'Copy text from photos.',
                           'locales': {'ja': {'name': 'テスト', 'short_description': '写真の文字をコピー。'}}}}
        for page in [gen.render_cards([app], overrides), gen.render_app_mini_card(app, overrides)]:
            self.assertEqual([l.text for l in Labels(page).labels if 'primary' in l.context],
                             ['Test & App — Copy text from photos.'])
        ja = gen.render_app_mini_card(app, overrides, 'ja')
        self.assertEqual(ja.count('href="/apps/test/ja/"'), 1)
        self.assertEqual(ja.count('>テスト</a>'), 1)
        self.assertEqual(ja.count('写真の文字をコピー。'), 1)
        self.assertIn('aria-label="App Storeで価格を確認　テスト"', ja)
        ko = gen.render_app_mini_card(app, overrides, 'ko')
        self.assertEqual([l.text for l in Labels(ko).labels if 'primary' in l.context],
                         ['테스트 — 사진과 스크린샷에서 글자를 복사합니다.'])

    def test_online_failure_never_uses_old_cache(self):
        with tempfile.TemporaryDirectory() as directory:
            cache = Path(directory) / 'cache.json'
            cache.write_text('{"results": []}')
            with patch.object(gen.urllib.request, 'urlopen', side_effect=urllib.error.URLError('offline')):
                with self.assertRaisesRegex(RuntimeError, 'Failed to fetch live'):
                    gen.fetch_lookup_payload(cache=cache)
            self.assertEqual(cache.read_text(), '{"results": []}')

    def test_offline_never_fetches_and_requires_valid_cache(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(gen.urllib.request, 'urlopen') as network:
            cache = Path(directory) / 'cache.json'
            with self.assertRaises(RuntimeError):
                gen.fetch_lookup_payload(cache=cache, offline=True)
            cache.write_text('invalid JSON')
            with self.assertRaises(RuntimeError):
                gen.fetch_lookup_payload(cache=cache, offline=True)
            cache.write_text('{"results": []}')
            self.assertEqual(gen.fetch_lookup_payload(cache=cache, offline=True), {'results': []})
            network.assert_not_called()

    def test_all_localized_snapshots_are_loaded_or_generation_stops(self):
        app = {'trackId': '1', 'trackName': 'Test', 'languages': ['ZH', 'KO']}
        with tempfile.TemporaryDirectory() as directory, patch.object(gen, 'ROOT_DIR', Path(directory)), patch.object(gen.urllib.request, 'urlopen') as network:
            (Path(directory) / 'data').mkdir()
            for code, spec in gen.LIGHT_LOCALES.items():
                text = '한국어로 작성한 설명입니다.' * 10 if code == 'ko' else '這是應用程式的說明文字。' * 10
                p = Path(directory) / f'data/app-store-lookup-cache-{code}.json'
                p.write_text(json.dumps({'results': [{'trackId': 1, 'trackName': code, 'description': text}]}))
            gen.attach_localized_listings([app], offline=True)
            self.assertEqual(set(app['l10n']), set(gen.LIGHT_LOCALES))
            p.unlink()
            with self.assertRaises(RuntimeError):
                gen.attach_localized_listings([app], offline=True)
            network.assert_not_called()
        with patch.object(gen, 'fetch_apps', side_effect=RuntimeError('missing snapshot')), patch.object(gen, 'update_apps_index') as write:
            with self.assertRaises(RuntimeError):
                gen.run_build(offline=True)
            write.assert_not_called()

    def test_home_count_and_independent_detail_store_links(self):
        with tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
            root = Path(directory)
            for name, filename in [('HOME_PAGE','ja.html'), ('HOME_PAGE_EN','en.html'), ('HOME_FEATURED_JSON','featured.json')]:
                stack.enter_context(patch.object(gen,name,root/filename))
            entries = [{'bundleId':'test','name':'テスト','q':'質問','d':'説明','en':{'name':'Test','q':'Question','d':'Description'}}]
            gen.HOME_FEATURED_JSON.write_text(json.dumps(entries))
            template = '<meta name="description" content="39 apps" data-home-count-template="{count} apps &amp; tools">\n<meta property="og:description" content="39 apps" data-home-count-template="{count} apps &amp; tools">\n<!-- HOME_COUNT_START -->39<!-- HOME_COUNT_END -->\n<!-- HOME_FEATURED_START --><!-- HOME_FEATURED_END -->'
            for page in (gen.HOME_PAGE,gen.HOME_PAGE_EN):page.write_text(template)
            apps=[{'bundleId':'test','slug':'test','trackViewUrl':'https://apps.apple.com/us/app/test/id1'}]
            ctx=gen.BuildContext()
            gen.update_home_featured(apps,ctx)
            for page,locale,detail in [(gen.HOME_PAGE,'jp','/apps/test/ja/'),(gen.HOME_PAGE_EN,'us','/apps/test/')]:
                text=page.read_text()
                self.assertEqual(text.count('content="1 apps &amp; tools"'),2)
                self.assertIn('<!-- HOME_COUNT_START -->1<!-- HOME_COUNT_END -->',text)
                self.assertIn('<article class="work">',text)
                self.assertIn(f'href="{detail}"',text)
                self.assertIn(f'href="https://apps.apple.com/{locale}/app/test/id1"',text)
                self.assertNotIn('<a class="work"',text)
                parser=PageParser();parser.feed(text)
                self.assertIn(detail,parser.links)
            before=[p.read_bytes() for p in (gen.HOME_PAGE,gen.HOME_PAGE_EN)]
            gen.update_home_featured(apps,ctx)
            self.assertEqual(before,[p.read_bytes() for p in (gen.HOME_PAGE,gen.HOME_PAGE_EN)])
            apps.append({'bundleId': 'local', 'slug': 'local', 'jpOnly': True})
            gen.HOME_FEATURED_JSON.write_text(json.dumps(entries + [dict(entries[0], bundleId='local')]))
            gen.update_home_featured(apps, ctx)
            self.assertEqual(gen.HOME_PAGE_EN.read_bytes(), before[1])
            self.assertEqual(gen.HOME_PAGE.read_text(), before[0].decode().replace('1 apps', '2 apps').replace('>1<', '>2<'))
            self.assertEqual(ctx.warnings, [])

    def test_jp_price_and_title_use_local_metadata(self):
        app={'trackId':'1','slug':'test','trackName':'Test','price':1.99,'priceJa':300,'currency':'USD','formattedPrice':'$1.99','trackViewUrl':'https://apps.apple.com/us/app/test/id1'}
        overrides={'1':{'locales':{'ja':{'name':'足はかる','page_title':'足はかる - 足サイズ自動計測と成長記録'}}}}
        content={'name':'足はかる','meta_description':'Description','faq':[]}
        graph=json.loads(gen.json_ld(app,content,'ja'))['@graph']
        offer=next(n for n in graph if n['@type']=='SoftwareApplication')['offers']
        self.assertEqual(offer['priceCurrency'],'JPY')
        self.assertEqual(offer['price'],'300')
        self.assertIn('/jp/',offer['url'])
        page=gen.render_detail_page(app,overrides,gen.BuildContext(),'ja')
        self.assertIn('<title>足はかる - 足サイズ自動計測と成長記録 | ZEC Apps</title>',page)
        self.assertIn('<h1>足はかる</h1>',page)

    def test_list_icons_have_small_sources_and_dimensions(self):
        app={'trackId':'1','slug':'test','trackName':'Test','artworkUrl512':'https://example.invalid/icon/512x512bb.jpg'}
        for page in [gen.render_cards([app],{}),gen.render_app_mini_card(app,{})]:
            self.assertIn('/128x128bb.jpg',page)
            self.assertNotIn('/512x512bb.jpg',page)
            self.assertRegex(page,r'<img[^>]+width="\d+" height="\d+"')

    def test_names_compare_against_correct_storefront_and_home(self):
        en={'trackName':'Big Text Note'};ja={'trackName':'大きい文字メモ - 筆談ボード'}
        override={'name':'Big Text Note','locales':{'ja':{'name':'大きな文字メモ','page_title':'Any descriptive title'}}}
        home={'name':ja['trackName'],'en':{'name':'Old English name'}}
        reasons=drift.name_drift(en,ja,override,home)
        self.assertEqual(len(reasons),2)
        self.assertTrue(any('overrides/ja' in r for r in reasons))
        self.assertTrue(any('home-featured/en' in r for r in reasons))
        override['locales']['ja']['name']=ja['trackName'];home['en']['name']=en['trackName']
        self.assertEqual(drift.name_drift(en,ja,override,home),[])

    def test_sitemap_uses_guide_revision_date(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            page = root / 'guides/test/index.html'
            page.parent.mkdir(parents=True)
            page.write_text('<script type="application/ld+json">{"dateModified": "2026-12-26"}</script>')
            url = gen.SITE_ORIGIN + '/guides/test/'
            sitemap = root / 'sitemap.xml'
            sitemap.write_text(f'<url><loc>{url}</loc><lastmod>2026-12-04</lastmod></url>')
            with patch.object(gen, 'ROOT_DIR', root), patch.object(gen, 'SITEMAP_XML', sitemap):
                gen.write_sitemap([url])
            self.assertIn(f'<loc>{url}</loc>\n    <lastmod>2026-12-26</lastmod>', sitemap.read_text())

    def test_sitemap_preserves_dates_and_content_difference_is_not_hidden(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(gen,'ROOT_DIR',Path(directory)), patch.object(gen,'SITEMAP_XML',Path(directory)/'sitemap.xml'):
            root=Path(directory);page=root/'apps/test/index.html';page.parent.mkdir(parents=True)
            url=gen.SITE_ORIGIN+'/apps/test/'
            gen.SITEMAP_XML.write_text(f'<urlset><url><loc>{url}</loc><lastmod>2020-01-01</lastmod></url></urlset>')
            gen.CHANGED_PAGES.clear();gen.write_sitemap([url])
            self.assertIn('<lastmod>2020-01-01</lastmod>',gen.SITEMAP_XML.read_text())
            gen.write_page(page,'correct content');gen.write_sitemap([url])
            baseline=gen.SITEMAP_XML.read_bytes()
            gen.CHANGED_PAGES.clear();gen.write_page(page,'correct content');gen.write_sitemap([url])
            self.assertEqual(baseline,gen.SITEMAP_XML.read_bytes())
            self.assertFalse(gen.CHANGED_PAGES)
            page.write_text('accidental edit')
            gen.write_page(page,'correct content')
            self.assertIn(page,gen.CHANGED_PAGES)
            self.assertNotEqual(page.read_text(),'accidental edit')


if __name__=='__main__':unittest.main()
