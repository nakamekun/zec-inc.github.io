#!/usr/bin/env python3
"""
Update apps/index.html, app detail pages, category pages, and crawl files.

App Store Lookup API data is the canonical app list. Optional copy, slug,
category, locale, FAQ, and screenshot overrides live in:
    data/app-details-overrides.json

Usage:
    python3 scripts/update_apps_page.py
    python3 scripts/update_apps_page.py --strict
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from text_wrap import render_label, render_units

DEVELOPER_ID = "1889726396"
DEVELOPER_NAME = "ZEC Inc."
LOOKUP_URL = (
    "https://itunes.apple.com/lookup"
    f"?id={DEVELOPER_ID}&entity=software&country=us&limit=200"
)
LOOKUP_URL_JP = LOOKUP_URL.replace("country=us", "country=jp")
SITE_ORIGIN = "https://zec-inc.jp"
ROOT_DIR = Path(__file__).resolve().parent.parent
APPS_DIR = ROOT_DIR / "apps"
APPS_PAGE = APPS_DIR / "index.html"
DETAIL_OVERRIDES = ROOT_DIR / "data" / "app-details-overrides.json"
LOOKUP_CACHE = ROOT_DIR / "data" / "app-store-lookup-cache.json"
LOOKUP_CACHE_JP = ROOT_DIR / "data" / "app-store-lookup-cache-jp.json"
APPS_MANIFEST = ROOT_DIR / "data" / "apps-manifest.json"
SITEMAP_XML = ROOT_DIR / "sitemap.xml"
HOME_PAGE = ROOT_DIR / "index.html"

FONTS_CSS = "https://fonts.googleapis.com/css2?family=Zen+Maru+Gothic:wght@700;900&family=Zen+Kaku+Gothic+New:wght@400;500;700&family=DM+Mono:wght@400;500&display=swap"
SITE_HEADER = """  <header class="site">
    <div class="site-in">
      <a class="logo" href="/"><i></i>ZEC</a>
      <nav aria-label="Primary">
        {nav}
      </nav>
    </div>
  </header>"""
SITE_FOOTER = """  <footer class="site-foot">
    <div class="site-in">
      <span>&copy; 2026 ZEC Inc.</span>
      <nav aria-label="Footer"><a href="/apps/">Apps</a><a href="/works/">Works</a><a href="/privacy.html">Privacy</a><a href="/support.html">Support</a></nav>
    </div>
  </footer>"""
HOME_FEATURED_JSON = ROOT_DIR / "data" / "home-featured.json"
HOME_FEATURED_START = "<!-- HOME_FEATURED_START -->"
HOME_FEATURED_END = "<!-- HOME_FEATURED_END -->"
HOME_COUNT_START = "<!-- HOME_COUNT_START -->"
HOME_COUNT_END = "<!-- HOME_COUNT_END -->"
ROBOTS_TXT = ROOT_DIR / "robots.txt"
LLMS_TXT = ROOT_DIR / "llms.txt"
START_MARKER = "<!-- APPS_LIST_START -->"
END_MARKER = "<!-- APPS_LIST_END -->"
DETAIL_MARKER = ".generated-app-detail"
CATEGORY_MARKER = ".generated-app-category"
LOCALE_INDEX_MARKER = ".generated-app-locale-index"

DEFAULT_LOCALE = "en"
HOME_PAGE_EN = ROOT_DIR / "en" / "index.html"

# Lightweight localized pages built only from the App Store's own localized listing (name, description,
# screenshots). An app gets a page in one of these languages only when its storefront listing is really
# written in that language (see localized_listing_ok).
LIGHT_LOCALES = {
    "zh-hans": {"country": "cn", "lang": "zh_cn", "html": "zh-Hans", "store_lang": "ZH"},
    "zh-hant": {"country": "tw", "lang": "zh_tw", "html": "zh-Hant", "store_lang": "ZH"},
    "ko": {"country": "kr", "lang": "ko_kr", "html": "ko", "store_lang": "KO"},
}
HTML_LANG = {code: value["html"] for code, value in LIGHT_LOCALES.items()}
HTML_LANG["pt-br"] = "pt-BR"
# Storefront and currency for editorial pages. Spanish has one shared page.
MANUAL_STORES = {
    "es": ("es", "EUR"), "de": ("de", "EUR"), "fr": ("fr", "EUR"),
    "pt-br": ("br", "BRL"), "pl": ("pl", "PLN"), "it": ("it", "EUR"),
}
MANUAL_LOCALES = set(MANUAL_STORES)
LANGUAGE_NAMES = {"en": "English", "ja": "日本語", "pt-br": "Português (Brasil)", "pl": "Polski", "it": "Italiano", "es": "Español", "de": "Deutsch", "fr": "Français", "zh-hans": "简体中文", "zh-hant": "繁體中文", "ko": "한국어"}

CATEGORY_DEFINITIONS = {
    "photo-memory": {
        "en": {
            "title": "Photo and Memory Apps",
            "description": "Simple iPhone apps for keeping everyday photos, memories, and visual records easier to continue.",
        },
        "ja": {
            "title": "写真・思い出のアプリ",
            "description": "毎日の写真や思い出、目で見て残す記録を続けやすくする、シンプルなiPhoneアプリです。",
        },
    },
    "travel": {
        "en": {
            "title": "Travel Apps",
            "description": "Small iPhone tools for trips, packing, phrases, schedules, and quick checks while away from home.",
        },
        "ja": {
            "title": "旅行のアプリ",
            "description": "旅行の持ち物・フレーズ・予定・出先でのちょっとした確認に使える、小さなiPhoneツールです。",
        },
    },
    "tap-tools": {
        "en": {
            "title": "Tap Tools",
            "description": "Fast one-purpose apps designed around quick taps, daily records, and small repeated actions.",
        },
        "ja": {
            "title": "タップ記録ツール",
            "description": "ワンタップの記録や毎日の小さな繰り返しに特化した、素早く使える単機能アプリです。",
        },
    },
    "widgets": {
        "en": {
            "title": "Widget-Friendly Apps",
            "description": "ZEC apps with widget-oriented use cases for glancing, checking, or continuing from the Home Screen.",
        },
        "ja": {
            "title": "ウィジェット対応アプリ",
            "description": "ホーム画面からひと目で確認・継続できる、ウィジェット活用を想定したZECアプリです。",
        },
    },
    "family": {
        "en": {
            "title": "Family Apps",
            "description": "Apps for household routines, family records, shared preparation, and simple daily checks.",
        },
        "ja": {
            "title": "家族向けアプリ",
            "description": "家庭のルーティンや家族の記録、準備の共有、毎日の簡単なチェックに使えるアプリです。",
        },
    },
    "productivity": {
        "en": {
            "title": "Productivity Apps",
            "description": "Focused iPhone apps for notes, planning, cleaning links, tracking, and getting small tasks done.",
        },
        "ja": {
            "title": "仕事効率化アプリ",
            "description": "メモ・計画・リンク整理・記録など、小さなタスクを片づけることに集中したiPhoneアプリです。",
        },
    },
}

UI_STRINGS = {
    "en": {
        "official_site": "Official site",
        "overview": "Overview",
        "audience": "Who It Is For",
        "features": "Main Features",
        "usage": "How to Use",
        "pricing": "Pricing",
        "pricing_note": "Pricing and availability can vary by country and may change on the App Store.",
        "privacy": "Privacy",
        "screenshots": "Screenshots",
        "faq": "FAQ",
        "app_store": "App Store",
        "view_on_app_store": "View on the App Store",
        "open_on_app_store": "Open {name} on the App Store",
        "all_apps": "All ZEC Apps",
        "last_updated": "Last updated",
        "details": "Details",
        "app_store_link": "App Store →",
        "apps_nav": "Apps",
        "apps_heading": "Apps",
        "language_names": LANGUAGE_NAMES,
        "home_nav": "Home",
        "apps_index_title": "ZEC Apps",
        "apps_index_description": "Official list of iPhone apps from ZEC Inc. Small, focused tools for daily records, quick checks, travel, family routines, and widgets.",
        "icon_alt": "{name} app icon",
        "screenshot_alt": "{name} screenshot",
    },
    "ja": {
        "official_site": "公式サイト",
        "overview": "概要",
        "audience": "こんな方に",
        "features": "主な機能",
        "usage": "使い方",
        "pricing": "価格",
        "pricing_note": "価格・提供状況は国や地域によって異なり、App Store上で変更される場合があります。",
        "store_note_heading": "価格とプライバシー",
        "store_note": "価格やプライバシーの詳しい情報は、App Storeでご確認ください。",
        "privacy": "プライバシー",
        "screenshots": "スクリーンショット",
        "faq": "よくある質問",
        "app_store": "App Store",
        "view_on_app_store": "App Storeで見る",
        "open_on_app_store": "{name} をApp Storeで開く",
        "all_apps": "ZECアプリ一覧",
        "last_updated": "最終更新日",
        "details": "詳細",
        "app_store_link": "App Store →",
        "apps_nav": "アプリ",
        "apps_heading": "アプリ一覧",
        "language_names": LANGUAGE_NAMES,
        "home_nav": "ホーム",
        "apps_index_title": "ZECのアプリ一覧",
        "apps_index_description": "合同会社ゼク（ZEC Inc.）が開発するiPhoneアプリの公式一覧です。毎日の記録・すばやい確認・旅行・家族の習慣・ウィジェットのための、小さくて目的のはっきりした道具を揃えています。",
        "icon_alt": "{name} のアプリアイコン",
        "screenshot_alt": "{name} のスクリーンショット",
    },
}
UI_STRINGS.update({
    "zh-hans": {
        "overview": "简介",
        "screenshots": "截图",
        "app_store": "App Store",
        "view_on_app_store": "在 App Store 查看",
        "open_on_app_store": "在 App Store 打开 {name}",
        "all_apps": "ZEC 应用一览",
        "last_updated": "最后更新",
        "details": "详情",
        "app_store_link": "App Store →",
        "apps_nav": "应用",
        "home_nav": "首页",
        "apps_heading": "应用一览",
        "language_names": LANGUAGE_NAMES,
        "apps_index_title": "ZEC 的 iPhone 应用",
        "apps_index_description": "ZEC Inc.（合同会社ゼク）开发的 iPhone 应用官方一览。这里列出已提供简体中文版的应用，都是专注于一件小事、简单好用的工具。",
        "store_note_heading": "价格与隐私",
        "edited_store_note": "价格、App 内购买与最新的隐私信息，请以 App Store 页面为准。",
        "store_note": "价格、App 内购买与最新的隐私信息，请以 App Store 页面为准。本页介绍文字来自 App Store 的应用说明。",
        "icon_alt": "{name} 的应用图标",
        "screenshot_alt": "{name} 的截图",
    },
    "zh-hant": {
        "overview": "簡介",
        "screenshots": "截圖",
        "app_store": "App Store",
        "view_on_app_store": "在 App Store 查看",
        "open_on_app_store": "在 App Store 開啟 {name}",
        "all_apps": "ZEC App 一覽",
        "last_updated": "最後更新",
        "details": "詳情",
        "app_store_link": "App Store →",
        "apps_nav": "App",
        "home_nav": "首頁",
        "apps_heading": "App 一覽",
        "language_names": LANGUAGE_NAMES,
        "apps_index_title": "ZEC 的 iPhone App",
        "apps_index_description": "ZEC Inc.（合同会社ゼク）開發的 iPhone App 官方一覽。這裡列出已提供繁體中文版的 App，每一款都專注於一件小事，簡單好用。",
        "store_note_heading": "價格與隱私",
        "edited_store_note": "價格、App 內購買與最新的隱私權資訊，請以 App Store 頁面為準。",
        "store_note": "價格、App 內購買與最新的隱私權資訊，請以 App Store 頁面為準。本頁的介紹文字取自 App Store 的 App 說明。",
        "icon_alt": "{name} 的 App 圖示",
        "screenshot_alt": "{name} 的截圖",
    },
    "ko": {
        "overview": "소개",
        "screenshots": "스크린샷",
        "app_store": "App Store",
        "view_on_app_store": "App Store에서 보기",
        "open_on_app_store": "App Store에서 {name} 열기",
        "all_apps": "ZEC 앱 목록",
        "last_updated": "최종 업데이트",
        "details": "자세히",
        "app_store_link": "App Store →",
        "apps_nav": "앱",
        "home_nav": "홈",
        "apps_heading": "앱 목록",
        "language_names": LANGUAGE_NAMES,
        "apps_index_title": "ZEC의 iPhone 앱",
        "apps_index_description": "ZEC Inc.(合同会社ゼク)가 만든 iPhone 앱 공식 목록입니다. 한국어를 지원하는 앱만 모았으며, 모두 한 가지 일에 집중한 간단한 도구입니다.",
        "store_note_heading": "가격 및 개인정보",
        "edited_store_note": "가격, 앱 내 구입, 최신 개인정보 처리 정보는 App Store 페이지에서 확인해 주세요.",
        "store_note": "가격, 앱 내 구입, 최신 개인정보 처리 정보는 App Store 페이지에서 확인해 주세요. 이 페이지의 소개 문구는 App Store의 앱 설명에서 가져왔습니다.",
        "icon_alt": "{name} 앱 아이콘",
        "screenshot_alt": "{name} 스크린샷",
    },
})

for _code, _extra in {'en': {'chip_free': 'Free download', 'chip_iphone': 'iPhone', 'chip_both': 'iPhone & iPad', 'chip_languages': '{n} languages', 'related': 'More apps in this category', 'breadcrumb': 'Breadcrumb', 'highlights': 'At a glance'}, 'ja': {'chip_free': 'ダウンロード無料', 'chip_iphone': 'iPhone', 'chip_both': 'iPhone・iPad', 'chip_languages': '{n}言語に対応', 'related': '同じカテゴリのアプリ', 'breadcrumb': 'パンくずリスト', 'highlights': 'ひと目でわかるポイント'}, 'zh-hans': {'chip_free': '免费下载', 'chip_iphone': 'iPhone', 'chip_both': 'iPhone 和 iPad', 'chip_languages': '支持 {n} 种语言', 'related': '同类应用', 'breadcrumb': '导航路径', 'highlights': '要点'}, 'zh-hant': {'chip_free': '免費下載', 'chip_iphone': 'iPhone', 'chip_both': 'iPhone 與 iPad', 'chip_languages': '支援 {n} 種語言', 'related': '同類 App', 'breadcrumb': '導覽路徑', 'highlights': '重點'}, 'ko': {'chip_free': '무료 다운로드', 'chip_iphone': 'iPhone', 'chip_both': 'iPhone·iPad', 'chip_languages': '{n}개 언어 지원', 'related': '같은 카테고리의 앱', 'breadcrumb': '이동 경로', 'highlights': '한눈에 보기'}}.items():
    UI_STRINGS[_code].update(_extra)

# Hand-written locales use the full detail-page template.
UI_STRINGS.update({'es': {'official_site': 'Sitio oficial',
        'overview': 'Descripción general',
        'audience': 'Para quién es',
        'features': 'Funciones principales',
        'usage': 'Cómo usarla',
        'pricing': 'Precio',
        'pricing_note': 'El precio y la disponibilidad pueden variar según el país y cambiar en el App Store.',
        'privacy': 'Privacidad',
        'screenshots': 'Capturas de pantalla',
        'faq': 'Preguntas frecuentes',
        'app_store': 'App Store',
        'view_on_app_store': 'Ver en el App Store',
        'open_on_app_store': 'Abrir {name} en el App Store',
        'all_apps': 'Volver a las apps de ZEC',
        'last_updated': 'Última actualización',
        'details': 'Detalles',
        'app_store_link': 'App Store →',
        'apps_nav': 'Apps',
        'apps_heading': 'Apps',
        'home_nav': 'Inicio',
        'apps_index_title': 'Apps de ZEC',
        'apps_index_description': 'Apps para iPhone de ZEC Inc. con contenido en español: herramientas sencillas '
                                  'para el día a día.',
        'icon_alt': 'Icono de {name}',
        'screenshot_alt': 'Captura de pantalla de {name}',
        'chip_free': 'Descarga gratuita',
        'chip_iphone': 'iPhone',
        'chip_both': 'iPhone y iPad',
        'chip_languages': '{n} idiomas',
        'related': 'Más apps de esta categoría',
        'breadcrumb': 'Ruta de navegación',
        'highlights': 'De un vistazo'},
 'de': {'official_site': 'Offizielle Website',
        'overview': 'Überblick',
        'audience': 'Für wen die App geeignet ist',
        'features': 'Hauptfunktionen',
        'usage': 'So funktioniert es',
        'pricing': 'Preis',
        'pricing_note': 'Preis und Verfügbarkeit können je nach Land variieren und sich im App Store ändern.',
        'privacy': 'Datenschutz',
        'screenshots': 'Screenshots',
        'faq': 'Häufige Fragen',
        'app_store': 'App Store',
        'view_on_app_store': 'Im App Store ansehen',
        'open_on_app_store': '{name} im App Store öffnen',
        'all_apps': 'Zurück zu den ZEC-Apps',
        'last_updated': 'Zuletzt aktualisiert',
        'details': 'Details',
        'app_store_link': 'App Store →',
        'apps_nav': 'Apps',
        'apps_heading': 'Apps',
        'home_nav': 'Startseite',
        'apps_index_title': 'ZEC-Apps',
        'apps_index_description': 'iPhone-Apps von ZEC Inc. mit deutschen Inhalten: einfache Werkzeuge für den '
                                  'Alltag.',
        'icon_alt': 'App-Symbol von {name}',
        'screenshot_alt': 'Screenshot von {name}',
        'chip_free': 'Kostenloser Download',
        'chip_iphone': 'iPhone',
        'chip_both': 'iPhone und iPad',
        'chip_languages': '{n} Sprachen',
        'related': 'Weitere Apps in dieser Kategorie',
        'breadcrumb': 'Brotkrumennavigation',
        'highlights': 'Auf einen Blick'},
 'fr': {'official_site': 'Site officiel',
        'overview': 'Vue d’ensemble',
        'audience': 'À qui s’adresse cette app',
        'features': 'Fonctionnalités principales',
        'usage': 'Mode d’emploi',
        'pricing': 'Tarif',
        'pricing_note': 'Le prix et la disponibilité peuvent varier selon le pays et changer sur l’App Store.',
        'privacy': 'Confidentialité',
        'screenshots': 'Captures d’écran',
        'faq': 'Questions fréquentes',
        'app_store': 'App Store',
        'view_on_app_store': 'Voir sur l’App Store',
        'open_on_app_store': 'Ouvrir {name} sur l’App Store',
        'all_apps': 'Retour aux apps ZEC',
        'last_updated': 'Dernière mise à jour',
        'details': 'Détails',
        'app_store_link': 'App Store →',
        'apps_nav': 'Apps',
        'apps_heading': 'Apps',
        'home_nav': 'Accueil',
        'apps_index_title': 'Apps ZEC',
        'apps_index_description': 'Apps iPhone de ZEC Inc. avec du contenu en français : des outils simples pour '
                                  'le quotidien.',
        'icon_alt': 'Icône de l’app {name}',
        'screenshot_alt': 'Capture d’écran de {name}',
        'chip_free': 'Téléchargement gratuit',
        'chip_iphone': 'iPhone',
        'chip_both': 'iPhone et iPad',
        'chip_languages': '{n} langues',
        'related': 'Autres apps de cette catégorie',
        'breadcrumb': 'Fil d’Ariane',
        'highlights': 'En un coup d’œil'}})
UI_STRINGS.update({
    "pt-br": {
        "official_site": "Site oficial",
        "overview": "Visão geral",
        "audience": "Para quem é",
        "features": "Principais recursos",
        "usage": "Como usar",
        "pricing": "Preço",
        "pricing_note": "O preço e a disponibilidade podem variar por país. Confira as condições atuais na App Store.",
        "privacy": "Privacidade",
        "screenshots": "Capturas de tela",
        "faq": "Perguntas frequentes",
        "app_store": "App Store",
        "view_on_app_store": "Ver na App Store",
        "open_on_app_store": "Abrir {name} na App Store",
        "all_apps": "Voltar aos apps da ZEC",
        "last_updated": "Última atualização",
        "details": "Detalhes",
        "app_store_link": "App Store →",
        "apps_nav": "Apps",
        "apps_heading": "Apps",
        "home_nav": "Início",
        "apps_index_title": "Apps da ZEC",
        "apps_index_description": "Veja como copiar texto de fotos e prints, medir o pé com uma folha A4 e esconder rostos ou placas em fotos e vídeos no iPhone.",
        "icon_alt": "Ícone de {name}",
        "screenshot_alt": "Captura de tela de {name}",
        "chip_free": "Download gratuito",
        "chip_iphone": "iPhone",
        "chip_both": "iPhone e iPad",
        "chip_languages": "{n} idiomas",
        "related": "Outros apps da mesma categoria",
        "breadcrumb": "Caminho de navegação",
        "highlights": "Destaques",
        "guides": "Guias",
        "enlarge": "Ampliar",
        "close": "Fechar",
        "previous": "Anterior",
        "next": "Próxima",
        "why": "Por que usar este app",
        "comparison": "Comparação",
        "suitability": "Para quem é indicado",
        "best_for": "Indicado para",
        "not_for": "Não indicado para",
        "option": "Opção",
        "good_at": "Pontos fortes",
        "trade_off": "Limitações",
        "checked_on": "Informações de {day:02d}/{month:02d}/{year}"
    },
    "pl": {
        "official_site": "Oficjalna strona",
        "overview": "Opis",
        "audience": "Dla kogo",
        "features": "Główne funkcje",
        "usage": "Jak korzystać z aplikacji",
        "pricing": "Cena",
        "pricing_note": "Cena i dostępność mogą się różnić w zależności od kraju. Sprawdź aktualne warunki w App Store.",
        "privacy": "Prywatność",
        "screenshots": "Zrzuty ekranu",
        "faq": "Częste pytania",
        "app_store": "App Store",
        "view_on_app_store": "Zobacz w App Store",
        "open_on_app_store": "Otwórz {name} w App Store",
        "all_apps": "Wróć do listy aplikacji ZEC",
        "last_updated": "Ostatnia aktualizacja",
        "details": "Szczegóły",
        "app_store_link": "App Store →",
        "apps_nav": "Aplikacje",
        "apps_heading": "Aplikacje",
        "home_nav": "Strona główna",
        "apps_index_title": "Aplikacje ZEC",
        "apps_index_description": "Zobacz, jak na iPhonie skopiować tekst ze zdjęcia, zmierzyć stopę dziecka lub zamazać twarz na filmie.",
        "icon_alt": "Ikona aplikacji {name}",
        "screenshot_alt": "Zrzut ekranu z aplikacji {name}",
        "chip_free": "Pobranie bezpłatne",
        "chip_iphone": "iPhone",
        "chip_both": "iPhone i iPad",
        "chip_languages": "Liczba języków: {n}",
        "related": "Inne aplikacje z tej kategorii",
        "breadcrumb": "Ścieżka nawigacji",
        "highlights": "Najważniejsze informacje",
        "guides": "Poradniki",
        "enlarge": "Powiększ",
        "close": "Zamknij",
        "previous": "Poprzedni",
        "next": "Następny",
        "why": "Dlaczego warto",
        "comparison": "Porównanie",
        "suitability": "Dla kogo jest ta aplikacja",
        "best_for": "Sprawdzi się dla",
        "not_for": "Nie sprawdzi się dla",
        "option": "Opcja",
        "good_at": "Zalety",
        "trade_off": "Ograniczenia",
        "checked_on": "Stan na {day:02d}.{month:02d}.{year}"
    },
    "it": {
        "official_site": "Sito ufficiale",
        "overview": "Panoramica",
        "audience": "A chi si rivolge",
        "features": "Funzioni principali",
        "usage": "Come si usa",
        "pricing": "Prezzo",
        "pricing_note": "Prezzo e disponibilità possono variare da un Paese all’altro. Controlla le condizioni aggiornate sull’App Store.",
        "privacy": "Privacy",
        "screenshots": "Schermate",
        "faq": "Domande frequenti",
        "app_store": "App Store",
        "view_on_app_store": "Vedi sull’App Store",
        "open_on_app_store": "Apri {name} sull’App Store",
        "all_apps": "Torna alle app di ZEC",
        "last_updated": "Ultimo aggiornamento",
        "details": "Dettagli",
        "app_store_link": "App Store →",
        "apps_nav": "App",
        "apps_heading": "App",
        "home_nav": "Pagina iniziale",
        "apps_index_title": "App di ZEC",
        "apps_index_description": "Scopri come copiare il testo da una foto, misurare il piede, sfocare volti e targhe o trascrivere parte di una registrazione su iPhone.",
        "icon_alt": "Icona di {name}",
        "screenshot_alt": "Schermata di {name}",
        "chip_free": "Download gratuito",
        "chip_iphone": "iPhone",
        "chip_both": "iPhone e iPad",
        "chip_languages": "{n} lingue",
        "related": "Altre app della stessa categoria",
        "breadcrumb": "Percorso di navigazione",
        "highlights": "In breve",
        "guides": "Guide",
        "enlarge": "Ingrandisci",
        "close": "Chiudi",
        "previous": "Precedente",
        "next": "Successiva",
        "why": "Perché usare questa app",
        "comparison": "Confronto",
        "suitability": "A chi è adatta",
        "best_for": "Ideale per",
        "not_for": "Non adatta a",
        "option": "Opzione",
        "good_at": "Punti di forza",
        "trade_off": "Limiti",
        "checked_on": "Informazioni aggiornate al {day:02d}/{month:02d}/{year}"
    }
})

# Header, footer and display controls shared by the directory and detail pages.
for _code, _labels in {
    "pt-br": ("Principal", "Rodapé", "Projetos", "Suporte", "Idioma", "Usar modo claro", "Usar modo escuro"),
    "pl": ("Nawigacja główna", "Stopka", "Projekty", "Pomoc", "Język", "Włącz tryb jasny", "Włącz tryb ciemny"),
    "it": ("Navigazione principale", "Piè di pagina", "Progetti", "Assistenza", "Lingua", "Attiva modalità chiara", "Attiva modalità scura"),
    "es": ("Principal", "Pie de página", "Proyectos", "Soporte", "Idioma", "Usar modo claro", "Usar modo oscuro"),
    "de": ("Hauptnavigation", "Fußzeile", "Projekte", "Hilfe", "Sprache", "Hellen Modus verwenden", "Dunklen Modus verwenden"),
    "fr": ("Navigation principale", "Pied de page", "Projets", "Assistance", "Langue", "Activer le mode clair", "Activer le mode sombre"),
}.items():
    UI_STRINGS[_code].update(zip(("primary", "footer", "works", "support", "language", "light", "dark"), _labels))

for _code in MANUAL_LOCALES:
    UI_STRINGS[_code]["language_names"] = LANGUAGE_NAMES
# 「使い方のガイド」欄の見出し(アプリ詳細ページ)
for _code, _label in {'en': 'Guides', 'ja': '使い方のガイド', 'zh-hans': '使用指南', 'zh-hant': '使用指南', 'ko': '사용 가이드',
                      'es': 'Guías', 'de': 'Anleitungen', 'fr': 'Guides'}.items():
    UI_STRINGS[_code]['guides'] = _label

for _code, _labels in {
    "en": ("Enlarge", "Close", "Previous", "Next"),
    "ja": ("拡大する", "閉じる", "前へ", "次へ"),
    "zh-hans": ("放大", "关闭", "上一张", "下一张"),
    "zh-hant": ("放大", "關閉", "上一張", "下一張"),
    "ko": ("확대하기", "닫기", "이전", "다음"),
    "es": ("Ampliar", "Cerrar", "Anterior", "Siguiente"),
    "de": ("Vergrößern", "Schließen", "Zurück", "Weiter"),
    "fr": ("Agrandir", "Fermer", "Précédent", "Suivant"),
}.items():
    UI_STRINGS[_code].update(zip(("enlarge", "close", "previous", "next"), _labels))

for _code, _labels in {'en': {'why': 'Why This App',
        'comparison': 'Comparison',
        'suitability': 'Who It Suits',
        'best_for': 'Best for',
        'not_for': 'Not for',
        'option': 'Option',
        'good_at': 'Good at',
        'trade_off': 'Trade-off',
        'checked_on': 'Information as of {year}-{month:02d}-{day:02d}'},
 'ja': {'why': 'なぜ要るか',
        'comparison': 'ほかの手段との比較',
        'suitability': '向いている人／向いていない人',
        'best_for': '向いている人',
        'not_for': '向いていない人',
        'option': '手段',
        'good_at': '得意なこと',
        'trade_off': '注意点',
        'checked_on': '{year}年{month}月{day}日時点の情報'},
 'es': {'why': 'Por qué esta app',
        'comparison': 'Comparación',
        'suitability': 'Para quién es adecuada',
        'best_for': 'Ideal para',
        'not_for': 'No es adecuada para',
        'option': 'Opción',
        'good_at': 'Puntos fuertes',
        'trade_off': 'Limitaciones',
        'checked_on': 'Información a fecha de {day:02d}/{month:02d}/{year}'},
 'de': {'why': 'Warum diese App',
        'comparison': 'Vergleich',
        'suitability': 'Für wen sie geeignet ist',
        'best_for': 'Geeignet für',
        'not_for': 'Nicht geeignet für',
        'option': 'Option',
        'good_at': 'Stärken',
        'trade_off': 'Einschränkungen',
        'checked_on': 'Stand: {day:02d}.{month:02d}.{year}'},
 'fr': {'why': 'Pourquoi cette app',
        'comparison': 'Comparaison',
        'suitability': 'À qui elle convient',
        'best_for': 'Idéale pour',
        'not_for': 'Ne convient pas à',
        'option': 'Option',
        'good_at': 'Points forts',
        'trade_off': 'Limites',
        'checked_on': 'Informations au {day:02d}/{month:02d}/{year}'},
 'zh-hans': {'why': '为什么需要这款应用',
             'comparison': '比较',
             'suitability': '适合与不适合的人群',
             'best_for': '适合人群',
             'not_for': '不适合人群',
             'option': '方式',
             'good_at': '优势',
             'trade_off': '局限',
             'checked_on': '信息截至{year}年{month}月{day}日'},
 'zh-hant': {'why': '為什麼需要這款 App',
             'comparison': '比較',
             'suitability': '適合與不適合的人群',
             'best_for': '適合對象',
             'not_for': '不適合對象',
             'option': '方式',
             'good_at': '優勢',
             'trade_off': '限制',
             'checked_on': '資訊截至{year}年{month}月{day}日'},
 'ko': {'why': '이 앱이 필요한 이유',
        'comparison': '비교',
        'suitability': '적합한 사용자와 적합하지 않은 사용자',
        'best_for': '추천 대상',
        'not_for': '추천하지 않는 대상',
        'option': '방법',
        'good_at': '장점',
        'trade_off': '제약',
        'checked_on': '{year}년 {month}월 {day}일 기준 정보'}}.items():
    UI_STRINGS[_code].update(_labels)

for _slug, _translations in {'photo-memory': {'es': {'title': 'Apps de fotos y recuerdos',
                         'description': 'Apps sencillas para iPhone que facilitan guardar fotos, recuerdos y '
                                        'registros visuales del día a día.'},
                  'de': {'title': 'Foto- und Erinnerungs-Apps',
                         'description': 'Einfache iPhone-Apps zum Festhalten alltäglicher Fotos, Erinnerungen und '
                                        'visueller Aufzeichnungen.'},
                  'fr': {'title': 'Apps photo et souvenirs',
                         'description': 'Des apps iPhone simples pour conserver les photos, les souvenirs et les '
                                        'traces visuelles du quotidien.'}},
 'travel': {'es': {'title': 'Apps de viaje',
                   'description': 'Pequeñas herramientas para preparar el equipaje, consultar frases y horarios y '
                                  'hacer comprobaciones durante un viaje.'},
            'de': {'title': 'Reise-Apps',
                   'description': 'Kleine iPhone-Werkzeuge für Gepäck, Redewendungen, Zeitpläne und schnelle '
                                  'Abfragen unterwegs.'},
            'fr': {'title': 'Apps de voyage',
                   'description': 'De petits outils pour les bagages, les expressions, les horaires et les '
                                  'vérifications en voyage.'}},
 'tap-tools': {'es': {'title': 'Herramientas de un toque',
                      'description': 'Apps centradas en registros rápidos y pequeñas acciones cotidianas con unos '
                                     'pocos toques.'},
               'de': {'title': 'Tools zum Antippen',
                      'description': 'Apps für schnelle Einträge und kleine, wiederkehrende Aufgaben mit wenigen '
                                     'Fingertipps.'},
               'fr': {'title': 'Outils en un geste',
                      'description': 'Des apps pour les enregistrements rapides et les petites actions répétées '
                                     'au quotidien.'}},
 'widgets': {'es': {'title': 'Apps con widgets',
                    'description': 'Apps de ZEC para consultar información y continuar tareas desde la pantalla '
                                   'de inicio.'},
             'de': {'title': 'Apps mit Widgets',
                    'description': 'ZEC-Apps zum schnellen Nachsehen und Fortsetzen von Aufgaben auf dem '
                                   'Home-Bildschirm.'},
             'fr': {'title': 'Apps avec widgets',
                    'description': 'Des apps ZEC pour consulter des informations et poursuivre des tâches depuis '
                                   'l’écran d’accueil.'}},
 'family': {'es': {'title': 'Apps para la familia',
                   'description': 'Apps para las rutinas del hogar, los registros familiares y los preparativos '
                                  'compartidos.'},
            'de': {'title': 'Familien-Apps',
                   'description': 'Apps für Haushaltsroutinen, Familienaufzeichnungen und gemeinsame '
                                  'Vorbereitungen.'},
            'fr': {'title': 'Apps pour la famille',
                   'description': 'Des apps pour les routines du foyer, les souvenirs familiaux et les '
                                  'préparatifs partagés.'}},
 'productivity': {'es': {'title': 'Apps de productividad',
                         'description': 'Apps para notas, planificación, limpieza de enlaces, seguimiento y '
                                        'pequeñas tareas.'},
                  'de': {'title': 'Produktivitäts-Apps',
                         'description': 'iPhone-Apps für Notizen, Planung, bereinigte Links, Protokolle und '
                                        'kleine Aufgaben.'},
                  'fr': {'title': 'Apps de productivité',
                         'description': 'Des apps iPhone pour les notes, la planification, le nettoyage de liens, '
                                        'le suivi et les petites tâches.'}}}.items():
    CATEGORY_DEFINITIONS[_slug].update(_translations)


APP_OVERRIDE_FIELDS = {
    "clip",  # {"name", "label"} for this locale only
    "slug",
    "site_url",  # optional: the app's own site (adds a button next to the App Store link)
    "name",
    "page_title",  # SEO title without changing the App Store display name
    "page_heading",
    "store_campaign",  # Short key for editorial detail buttons
    "tagline",
    "short_description",
    "meta_description",
    "overview",
    "audience",
    "target_users",
    "features",
    "usage",
    "how_to_use",
    "pricing",
    "privacy",
    "faq",
    "screenshots",
    "categories",
    "locales",
    "why",
    "comparison",
    "best_for",
    "not_for",
    "guide_url",  # 後方互換: ガイド1本の旧形式(guides があればそちらが正)
    "guide_title",
    "guides",  # 使い方のガイド [{"url","title"}] ロケール別。英語は直下、他言語は locales[locale]
    "showcase",  # 画像つきの見せ場 {"title","lead"?,"items":[{"image"?,"title","text"}]}。画像は英語側の items から番号で引き継ぐ
}
LOCALE_OVERRIDE_FIELDS = APP_OVERRIDE_FIELDS - {"slug", "categories", "locales", "store_campaign"}
OPTIONAL_DETAIL_FIELDS = {"why", "comparison", "best_for", "not_for"}


CHANGED_PAGES: set[Path] = set()


def write_page(path: Path, text: str) -> None:
    """Write a generated page and remember whether its content changed (drives sitemap lastmod)."""
    try:
        previous = path.read_text(encoding="utf-8")
    except (FileNotFoundError, UnicodeDecodeError):
        previous = None
    if previous != text:
        CHANGED_PAGES.add(path)
        path.write_text(text, encoding="utf-8", newline="\n")


@dataclass
class BuildContext:
    strict: bool = False
    warnings: list[str] = field(default_factory=list)

    def warn(self, message: str) -> None:
        self.warnings.append(message)


def fetch_lookup_payload(url: str = LOOKUP_URL, cache: Path = LOOKUP_CACHE, *, offline: bool = False) -> dict[str, Any]:
    if offline:
        try:
            return json.loads(cache.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"Cannot read required offline lookup cache {cache}: {exc}") from exc
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "zec-inc.github.io apps updater/2.0",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            payload = json.load(response)
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        return payload
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Failed to fetch live App Store data ({url}): {exc}. No pages were regenerated.") from exc


# Apps no longer on sale. Apple's developer listing can keep returning them for a while,
# so they are left out here. Remove the id to list the app again.
OFF_SALE_APP_IDS = {
    "6768640767",  # Compound Interest - AssetCurve (2026-12-31)
    "6772096993",  # Hong Kong Phrase Card (2026-12-31)
}


def storefront_apps(payload: dict[str, Any]) -> dict[str, dict[str, Any]]:
    by_id = {}
    for item in payload.get("results", []):
        if item.get("kind") != "software":
            continue
        if str(item.get("artistId", "")).strip() != DEVELOPER_ID:
            continue
        names = {str(item.get("artistName", "")).strip(), str(item.get("sellerName", "")).strip()}
        if DEVELOPER_NAME not in names:
            continue

        track_id = str(item.get("trackId") or "").strip()
        if not track_id or not all(str(item.get(key) or "").strip() for key in ("trackName", "trackViewUrl")):
            continue
        if track_id in OFF_SALE_APP_IDS:
            continue
        by_id[track_id] = item
    return by_id


def fetch_apps(*, offline: bool = False) -> list[dict[str, Any]]:
    us_by_id = storefront_apps(fetch_lookup_payload(offline=offline))
    jp_by_id = storefront_apps(fetch_lookup_payload(LOOKUP_URL_JP, LOOKUP_CACHE_JP, offline=offline))
    if not us_by_id:
        raise RuntimeError("No ZEC Inc. software apps were found in the US App Store payload.")

    # Preserve US order and metadata. Append Japan-exclusive listings after all existing apps.
    apps: list[dict[str, Any]] = []
    for track_id in us_by_id | jp_by_id:
        jp_item = jp_by_id.get(track_id, {})
        item = us_by_id.get(track_id, jp_item)
        apps.append(
            {
                "trackId": track_id,
                "languages": [str(c) for c in item.get("languageCodesISO2A") or []],
                "screenshotUrlsJa": jp_item.get("screenshotUrls") if isinstance(jp_item.get("screenshotUrls"), list) else [],
                "ipadScreenshotUrlsJa": jp_item.get("ipadScreenshotUrls") if isinstance(jp_item.get("ipadScreenshotUrls"), list) else [],
                "trackName": str(item["trackName"]).strip(),
                "bundleId": str(item.get("bundleId", "")).strip(),
                "primaryGenreName": str(item.get("primaryGenreName", "")).strip(),
                "trackViewUrl": str(item["trackViewUrl"]).strip(),
                "artworkUrl100": str(item.get("artworkUrl100", "")).strip(),
                "artworkUrl512": str(item.get("artworkUrl512", "")).strip(),
                "description": str(item.get("description", "")).strip(),
                "releaseNotes": str(item.get("releaseNotes", "")).strip(),
                "screenshotUrls": item.get("screenshotUrls") if isinstance(item.get("screenshotUrls"), list) else [],
                "ipadScreenshotUrls": item.get("ipadScreenshotUrls") if isinstance(item.get("ipadScreenshotUrls"), list) else [],
                "formattedPrice": str(item.get("formattedPrice", "")).strip(),
                "formattedPriceJa": str(jp_item.get("formattedPrice") or "").strip(),
                "supportedDevices": [str(d) for d in item.get("supportedDevices") or []],
                "price": item.get("price"),
                "priceJa": jp_item.get("price"),
                "currency": str(item.get("currency", "")).strip(),
                "version": str(item.get("version") or "").strip(),
                "versionJa": str(jp_item.get("version") or "").strip(),
                "currentVersionReleaseDateJa": str(jp_item.get("currentVersionReleaseDate") or "").strip(),
                "releaseDate": str(item.get("releaseDate", "")).strip(),
                "currentVersionReleaseDate": str(item.get("currentVersionReleaseDate", "")).strip(),
                "minimumOsVersion": str(item.get("minimumOsVersion", "")).strip(),
                "contentAdvisoryRating": str(item.get("contentAdvisoryRating", "")).strip(),
            }
        )
        if track_id not in us_by_id:
            apps[-1]["jpOnly"] = True
    attach_localized_listings(apps, offline=offline)
    return apps


KANA_RE = re.compile(r"[\u3040-\u30ff]")
HAN_RE = re.compile(r"[\u4e00-\u9fff]")
HANGUL_RE = re.compile(r"[\uac00-\ud7af]")


def localized_listing_ok(description: str, store_lang: str) -> bool:
    """True when a storefront description is really written in that language (not the ja/en fallback)."""
    if store_lang == "ZH":
        return len(HAN_RE.findall(description)) >= 30 and len(KANA_RE.findall(description)) < 3
    if store_lang == "KO":
        return len(HANGUL_RE.findall(description)) >= 30
    return False


def attach_localized_listings(apps: list[dict[str, Any]], *, offline: bool = False) -> None:
    for code, spec in LIGHT_LOCALES.items():
        url = LOOKUP_URL.replace("country=us", f"country={spec['country']}&lang={spec['lang']}")
        cache = ROOT_DIR / "data" / f"app-store-lookup-cache-{code}.json"
        payload = fetch_lookup_payload(url, cache, offline=offline)
        by_id = {str(item.get("trackId", "")): item for item in payload.get("results", [])}
        for app in apps:
            item = by_id.get(app["trackId"])
            if app.get("jpOnly") or not item or spec["store_lang"] not in app.get("languages", []):
                continue
            description = str(item.get("description", "")).strip()
            if not localized_listing_ok(description, spec["store_lang"]):
                continue
            app.setdefault("l10n", {})[code] = {
                "trackName": str(item.get("trackName", "")).strip() or app["trackName"],
                "description": description,
                "screenshotUrls": [u for u in (item.get("screenshotUrls") or []) + (item.get("ipadScreenshotUrls") or []) if isinstance(u, str) and u.startswith("https://")],
            }


def slugify(text: str, fallback: str = "") -> str:
    normalized = unicodedata.normalize("NFKD", text)
    ascii_text = normalized.encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", ascii_text).strip("-").lower()
    return slug or fallback


def clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", str(text)).strip()


def truncate_text(text: str, max_length: int) -> str:
    text = clean_text(text)
    if len(text) <= max_length:
        return text
    clipped = text[: max_length - 3].rstrip()
    boundary = max(clipped.rfind(" "), clipped.rfind("、"))
    if boundary >= max_length // 2:
        clipped = clipped[:boundary].rstrip(" ,;:-")
    return clipped + "..."


def load_overrides(ctx: BuildContext) -> dict[str, Any]:
    if not DETAIL_OVERRIDES.exists():
        return {}
    try:
        payload = json.loads(DETAIL_OVERRIDES.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Invalid app detail overrides JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise RuntimeError("App detail overrides must be a JSON object.")
    validate_overrides(payload, ctx)
    return payload


def validate_overrides(overrides: dict[str, Any], ctx: BuildContext) -> None:
    for key, value in overrides.items():
        if not isinstance(value, dict):
            ctx.warn(f"Override '{key}' must be an object.")
            continue
        validate_override_object(f"Override '{key}'", value, APP_OVERRIDE_FIELDS, ctx)
        locales = value.get("locales")
        if locales is not None:
            if not isinstance(locales, dict):
                ctx.warn(f"Override '{key}'.locales must be an object.")
            else:
                for locale, locale_value in locales.items():
                    if not isinstance(locale_value, dict):
                        ctx.warn(f"Override '{key}'.locales.{locale} must be an object.")
                        continue
                    validate_override_object(
                        f"Override '{key}'.locales.{locale}",
                        locale_value,
                        LOCALE_OVERRIDE_FIELDS,
                        ctx,
                    )


def validate_override_object(label: str, value: dict[str, Any], allowed: set[str], ctx: BuildContext) -> None:
    for field_name, field_value in value.items():
        if field_name not in allowed:
            ctx.warn(f"{label} has unknown field '{field_name}'.")
            continue
        if field_name == "store_campaign":
            if not isinstance(field_value, str) or not re.fullmatch(r"[a-z0-9-]{1,35}", field_value):
                ctx.warn(f"{label}.store_campaign must be a short lowercase campaign key (max 35).")
        elif field_name in {"slug", "name", "page_title", "page_heading", "tagline", "short_description", "meta_description", "pricing", "privacy"}:
            if not isinstance(field_value, str):
                ctx.warn(f"{label}.{field_name} must be a string.")
        elif field_name in {"overview", "audience", "target_users", "features", "usage", "how_to_use", "screenshots", "categories", "why", "best_for", "not_for"}:
            if not isinstance(field_value, list) or not all(isinstance(item, str) for item in field_value):
                ctx.warn(f"{label}.{field_name} must be a list of strings.")
        elif field_name in {"guide_url", "guide_title", "site_url"}:
            if not isinstance(field_value, str):
                ctx.warn(f"{label}.{field_name} must be a string.")
        elif field_name == "guides":
            if not isinstance(field_value, list):
                ctx.warn(f"{label}.guides must be a list of url/title objects.")
            else:
                for index, item in enumerate(field_value):
                    if not isinstance(item, dict) or not isinstance(item.get("url"), str) or not isinstance(item.get("title"), str):
                        ctx.warn(f"{label}.guides[{index}] must contain string url and title fields.")
        elif field_name == "comparison":
            validate_comparison(f"{label}.comparison", field_value, ctx)
        elif field_name == "showcase":
            validate_showcase(f"{label}.showcase", field_value, ctx)
        elif field_name == "faq":
            if not isinstance(field_value, list):
                ctx.warn(f"{label}.faq must be a list of question/answer objects.")
            else:
                for index, item in enumerate(field_value):
                    if not isinstance(item, dict) or not isinstance(item.get("question"), str) or not isinstance(item.get("answer"), str):
                        ctx.warn(f"{label}.faq[{index}] must contain string question and answer fields.")


def validate_showcase(label: str, value: Any, ctx: BuildContext) -> bool:
    before = len(ctx.warnings)
    if not isinstance(value, dict) or not isinstance(value.get("title"), str):
        ctx.warn(f"{label} must be an object with a string title.")
        return False
    if "lead" in value and not isinstance(value["lead"], str):
        ctx.warn(f"{label}.lead must be a string.")
    items = value.get("items")
    if not isinstance(items, list) or not items:
        ctx.warn(f"{label}.items must be a non-empty list.")
        return False
    for index, item in enumerate(items):
        if not isinstance(item, dict) or not isinstance(item.get("title"), str) or not isinstance(item.get("text"), str):
            ctx.warn(f"{label}.items[{index}] must contain string title and text fields.")
        elif "image" in item and not (isinstance(item["image"], str) and (ROOT_DIR / item["image"].lstrip("/")).is_file()):
            ctx.warn(f"{label}.items[{index}].image must be an existing file under the site root.")
    return len(ctx.warnings) == before


def resolve_showcase(app: dict[str, Any], overrides: dict[str, Any], locale: str) -> dict[str, Any] | None:
    # 英語ページは直下、ほかの言語は locales[locale] にあるときだけ出す(英語の文を他言語ページに混ぜない)。
    base = app_override_for(app, overrides).get("showcase")
    if locale == "en":
        chosen = base
    else:
        chosen = ((app_override_for(app, overrides).get("locales") or {}).get(locale) or {}).get("showcase")
    if not chosen or not validate_showcase("showcase", chosen, BuildContext()):
        return None
    base_items = base.get("items", []) if isinstance(base, dict) else []
    items = []
    for index, item in enumerate(chosen["items"]):
        merged = dict(item)
        if "image" not in merged and index < len(base_items) and isinstance(base_items[index], dict) and base_items[index].get("image"):
            merged["image"] = base_items[index]["image"]
        items.append(merged)
    return {"title": chosen["title"], "lead": chosen.get("lead", ""), "items": items}


def validate_comparison(label: str, value: Any, ctx: BuildContext) -> bool:
    before = len(ctx.warnings)
    if not isinstance(value, dict):
        ctx.warn(f"{label} must be an object.")
        return False
    for key in ("intro", "checked_on", "summary"):
        if not isinstance(value.get(key), str):
            ctx.warn(f"{label}.{key} must be a string.")
    checked_on = value.get("checked_on")
    if isinstance(checked_on, str):
        try:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", checked_on):
                raise ValueError
            datetime.strptime(checked_on, "%Y-%m-%d")
        except ValueError:
            ctx.warn(f"{label}.checked_on must be a valid YYYY-MM-DD date.")
    rows = value.get("rows")
    if not isinstance(rows, list):
        ctx.warn(f"{label}.rows must be a list of objects.")
    else:
        for index, row in enumerate(rows):
            row_label = f"{label}.rows[{index}]"
            if not isinstance(row, dict):
                ctx.warn(f"{row_label} must be an object.")
                continue
            for key in ("option", "good_at", "trade_off"):
                if not isinstance(row.get(key), str):
                    ctx.warn(f"{row_label}.{key} must be a string.")
            if row.get("kind") not in ("built-in", "app", "web", "manual"):
                ctx.warn(f"{row_label}.kind must be built-in, app, web, or manual.")
    return len(ctx.warnings) == before


def app_override_for(app: dict[str, Any], overrides: dict[str, Any]) -> dict[str, Any]:
    candidates = [
        str(app.get("trackId", "")).strip(),
        str(app.get("slug", "")).strip(),
        slugify(str(app.get("trackName", "")).strip()),
    ]
    for key in candidates:
        if key and isinstance(overrides.get(key), dict):
            return overrides[key]
    return {}


def localized_override(app: dict[str, Any], overrides: dict[str, Any], locale: str) -> dict[str, Any]:
    app_override = app_override_for(app, overrides)
    locales = app_override.get("locales")
    if isinstance(locales, dict) and isinstance(locales.get(locale), dict):
        merged = {key: value for key, value in app_override.items() if key not in {"locales", "showcase", "clip"} and key not in OPTIONAL_DETAIL_FIELDS}
        merged.update(locales[locale])
        return merged
    return app_override


def has_manual_content(value: Any) -> bool:
    """Empty locale blocks and metadata alone must not create translated pages."""
    if not isinstance(value, dict):
        return False
    copy_fields = LOCALE_OVERRIDE_FIELDS - {"site_url", "screenshots"}
    return any(
        (isinstance(item, str) and bool(item.strip()))
        or (isinstance(item, list) and any(
            (isinstance(entry, str) and bool(entry.strip()))
            or (isinstance(entry, dict) and bool(entry.get("question")) and bool(entry.get("answer")))
            for entry in item
        ))
        or (key == "comparison" and isinstance(item, dict) and bool(item.get("rows")))
        for key, item in value.items() if key in copy_fields
    )


def app_locales(app: dict[str, Any], overrides: dict[str, Any]) -> list[str]:
    if app.get("jpOnly"):
        return ["ja"]
    override = app_override_for(app, overrides)
    locales = override.get("locales")
    extra: list[str] = []
    if isinstance(locales, dict):
        extra = sorted(
            locale
            for locale, value in locales.items()
            if locale != DEFAULT_LOCALE and isinstance(value, dict) and locale in UI_STRINGS
            and locale not in LIGHT_LOCALES  # ko/zh の有無は App Store の掲載文で決まる(overrides の guides だけではページを作らない)
            and (locale not in MANUAL_LOCALES or has_manual_content(value))
        )
    light = [code for code in LIGHT_LOCALES if code in app.get("l10n", {})]
    return [DEFAULT_LOCALE] + extra + light


def listing_apps(apps: list[dict[str, Any]], overrides: dict[str, Any], locale: str) -> list[dict[str, Any]]:
    # The Japanese directory also lists US apps awaiting Japanese copy, linking to English.
    if locale == "ja":
        return apps
    return [app for app in apps if locale in app_locales(app, overrides)]


def site_locales(overrides: dict[str, Any]) -> list[str]:
    found: set[str] = set()
    for value in overrides.values():
        if isinstance(value, dict) and isinstance(value.get("locales"), dict):
            found.update(
                locale
                for locale, locale_value in value["locales"].items()
                if locale != DEFAULT_LOCALE and isinstance(locale_value, dict) and locale in UI_STRINGS
                and locale not in LIGHT_LOCALES
                and (locale not in MANUAL_LOCALES or has_manual_content(locale_value))
            )
    return sorted(found)


def ui_strings(locale: str) -> dict[str, Any]:
    return UI_STRINGS.get(locale, UI_STRINGS[DEFAULT_LOCALE])


def assign_slugs(apps: list[dict[str, Any]], overrides: dict[str, Any], ctx: BuildContext) -> list[dict[str, Any]]:
    used: dict[str, str] = {}
    for app in apps:
        app_override = app_override_for(app, overrides)
        preferred = str(app_override.get("slug", "")).strip()
        bundle_tail = str(app.get("bundleId", "")).strip().split(".")[-1]
        fallback = slugify(bundle_tail, f"app-{app.get('trackId') or len(used) + 1}")
        base_slug = slugify(preferred or str(app.get("trackName", "")), fallback)
        if not base_slug:
            raise RuntimeError(f"Could not create slug for app {app!r}")
        slug = base_slug
        suffix = 2
        while slug in used:
            ctx.warn(f"Slug collision for '{base_slug}' between '{used[slug]}' and '{app.get('trackName')}'.")
            slug = f"{base_slug}-{suffix}"
            suffix += 1
        used[slug] = str(app.get("trackName", ""))
        app["slug"] = slug
    return apps


def short_description(app: dict[str, Any], overrides: dict[str, Any] | None = None, locale: str = DEFAULT_LOCALE) -> str:
    if locale in LIGHT_LOCALES:
        # Keep the local listing as fallback, without inheriting English copy.
        copy = app_override_for(app, overrides or {}).get("locales", {}).get(locale, {})
        summary = override_string(copy.get("short_description"), "")
        return truncate_text(summary, 110) if summary else light_short_description(app, locale)
    override = localized_override(app, overrides or {}, locale)
    explicit = override.get("short_description") or override.get("tagline")
    if isinstance(explicit, str) and explicit.strip():
        return truncate_text(explicit, 110)

    text = app.get("description") or app.get("releaseNotes") or ""
    text = clean_text(text)
    track_name = str(app.get("trackName", "")).strip()
    stripped_title_prefix = False
    if track_name and text.casefold().startswith(track_name.casefold()):
        remainder = text[len(track_name):]
        if remainder.startswith("?") or remainder.startswith("!"):
            text = remainder.lstrip(" -–—:?!.,")
            stripped_title_prefix = True
    if text:
        sentences = [segment.strip() for segment in re.split(r"(?<=[.!?])\s+", text) if segment.strip()]
        sentence = next((candidate for candidate in sentences if len(candidate) >= 20), sentences[0] if sentences else text)
        if stripped_title_prefix and sentence and sentence[:1].islower():
            sentence = f"{track_name} {sentence}"
        return truncate_text(sentence, 110)
    genre = str(app.get("primaryGenreName", "")).strip()
    return genre or "Focused iPhone app from ZEC Inc."


def paragraphs_from_description(app: dict[str, Any], limit: int = 2) -> list[str]:
    description = str(app.get("description", "")).strip()
    if not description:
        return [f"{app_name(app)} is a focused iPhone app from ZEC Inc. for a small everyday task."]
    raw_paragraphs = [clean_text(part) for part in re.split(r"\n\s*\n", description) if clean_text(part)]
    paragraphs = [part for part in raw_paragraphs if part.casefold() != app_name(app).casefold()]
    return paragraphs[:limit] or [clean_text(description)]


def sentence_candidates(app: dict[str, Any]) -> list[str]:
    text = clean_text(app.get("description") or app.get("releaseNotes") or "")
    if not text:
        return []
    return [part.strip(" -") for part in re.split(r"(?<=[.!?])\s+", text) if len(part.strip()) >= 18]


def generated_features(app: dict[str, Any]) -> list[str]:
    features: list[str] = []
    for sentence in sentence_candidates(app):
        if sentence.casefold().startswith(app_name(app).casefold()) and len(sentence) < 42:
            continue
        features.append(truncate_text(sentence, 120))
        if len(features) >= 4:
            break
    fallback = [
        "Quick access to the app's main task",
        "Simple screens designed for repeated daily use",
        "Focused controls without unnecessary setup",
        "Available from the App Store for iPhone users",
    ]
    for item in fallback:
        if len(features) >= 4:
            break
        features.append(item)
    return features


def generated_audience(app: dict[str, Any]) -> list[str]:
    genre = str(app.get("primaryGenreName") or "Utilities").lower()
    return [
        f"People looking for a simple {genre} app for one focused task",
        "Users who prefer lightweight tools over complex all-in-one apps",
        "iPhone users who want an official source before installing from the App Store",
    ]


def generated_usage(app: dict[str, Any]) -> list[str]:
    return [
        f"Install {app_name(app)} from the App Store.",
        "Open the app and complete the first screen or setup shown in the app.",
        "Use the main action whenever the task comes up.",
        "Return to the app when you want to review, adjust, or repeat the task.",
    ]


def generated_faq(app: dict[str, Any], locale: str = DEFAULT_LOCALE) -> list[dict[str, str]]:
    name = app_name(app)
    price = price_text(app, locale)
    return [
        {
            "question": f"What is {name} for?",
            "answer": f"{name} is a focused iPhone app from ZEC Inc. The page above summarizes its purpose, intended users, and basic usage.",
        },
        {
            "question": f"Where can I download {name}?",
            "answer": f"You can download {name} from its official App Store page linked on this page.",
        },
        {
            "question": f"How much does {name} cost?",
            "answer": f"The App Store currently reports the price as {price}. App Store pricing and availability may vary by country or change over time.",
        },
        {
            "question": "Where can I check privacy information?",
            "answer": "The App Store product page contains Apple's current privacy labels and related disclosure information for this app.",
        },
    ]


def app_name(app: dict[str, Any]) -> str:
    return str(app.get("trackName") or "ZEC App").strip() or "ZEC App"


def display_name(app: dict[str, Any], overrides: dict[str, Any], locale: str = DEFAULT_LOCALE) -> str:
    if locale in LIGHT_LOCALES:
        return str(app.get("l10n", {}).get(locale, {}).get("trackName") or app_name(app))
    return override_string(localized_override(app, overrides, locale).get("name"), app_name(app))


def override_string(value: Any, fallback: str) -> str:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return fallback


def clean_editorial_text(text: str) -> str:
    # Preserve nonbreaking spaces used for units and French punctuation.
    return re.sub(r"[^\S\u00a0\u202f]+", " ", str(text)).strip()


def override_list(value: Any, fallback: list[str]) -> list[str]:
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        cleaned = [clean_editorial_text(item) for item in value if item.strip()]
        if cleaned:
            return cleaned
    return fallback


def override_faq(value: Any, fallback: list[dict[str, str]]) -> list[dict[str, str]]:
    if not isinstance(value, list):
        return fallback
    faq: list[dict[str, str]] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        question = clean_editorial_text(item.get("question", ""))
        answer = clean_editorial_text(item.get("answer", ""))
        if question and answer:
            faq.append({"question": question, "answer": answer})
    return faq or fallback


def jp_price(app: dict[str, Any]) -> int | None:
    # Japanese storefront prices are whole yen. Never infer zero from a missing value.
    raw = str(app.get("priceJa"))
    return int(raw.split(".")[0]) if re.fullmatch(r"[0-9]+(?:\.0+)?", raw) else None


def jp_download_price(app: dict[str, Any]) -> str:
    price = jp_price(app)
    if price == 0:
        return "無料で始める"
    return str(app.get("formattedPriceJa") or "").strip() if price else ""


def jp_store_label(app: dict[str, Any]) -> str:
    label = jp_download_price(app)
    return f"App Store　{label}" if label else "App Storeで価格を確認"


def price_text(app: dict[str, Any], locale: str = DEFAULT_LOCALE) -> str:
    if locale == "ja":
        return jp_download_price(app) or "App Storeで価格を確認"
    if locale in MANUAL_LOCALES:
        return ui_strings(locale)["chip_free" if app.get("price") in (0, 0.0, "0") else "view_on_app_store"]
    formatted = str(app.get("formattedPrice", "")).strip()
    if formatted:
        return formatted
    if app.get("price") in (0, 0.0, "0"):
        return "Free"
    return "See the App Store"


def release_info(app: dict[str, Any], locale: str) -> tuple[str, str]:
    # The US lookup snapshot is not a release record for other storefronts.
    if locale in MANUAL_LOCALES:
        return "", ""
    suffix = "Ja" if locale == "ja" else ""
    version = str(app.get("version" + suffix) or "")
    raw = str(app.get("currentVersionReleaseDate" + suffix) or "")
    try:
        date = datetime.fromisoformat(raw.replace("Z", "+00:00")).date().isoformat()
    except ValueError:
        date = ""
    return version, date


def render_updated(app: dict[str, Any], locale: str) -> str:
    _, date = release_info(app, locale)
    if not date:
        return ""
    return f'<p class="meta">{html.escape(ui_strings(locale)["last_updated"])}: {date}</p>'


def page_href(app: dict[str, Any], locale: str = DEFAULT_LOCALE) -> str:
    slug = str(app.get("slug", "")).strip()
    if locale == DEFAULT_LOCALE:
        return f"/apps/{slug}/"
    return f"/apps/{slug}/{locale}/"


def page_url(app: dict[str, Any], locale: str = DEFAULT_LOCALE) -> str:
    return SITE_ORIGIN + page_href(app, locale)


def category_href(slug: str, locale: str = DEFAULT_LOCALE) -> str:
    if locale == DEFAULT_LOCALE:
        return f"/apps/{slug}/"
    return f"/apps/{slug}/{locale}/"


def category_url(slug: str, locale: str = DEFAULT_LOCALE) -> str:
    return SITE_ORIGIN + category_href(slug, locale)


def apps_index_href(locale: str = DEFAULT_LOCALE) -> str:
    if locale == DEFAULT_LOCALE:
        return "/apps/"
    return f"/apps/{locale}/"


def apps_index_url(locale: str = DEFAULT_LOCALE) -> str:
    return SITE_ORIGIN + apps_index_href(locale)


def hreflang_alternates(locales: list[str], url_for) -> list[tuple[str, str]]:
    if len(locales) < 2:
        return []
    alternates = [(HTML_LANG.get(locale, locale), url_for(locale)) for locale in locales]
    alternates.append(("x-default", url_for(DEFAULT_LOCALE)))
    return alternates


def language_links(locales: list[str], current: str, href_for) -> list[tuple[str, str, str]]:
    names = ui_strings(current).get("language_names", {})
    return [
        (href_for(locale), str(names.get(locale, locale)), HTML_LANG.get(locale, locale))
        for locale in locales
        if locale != current
    ]


def asset_url(path: Path) -> str:
    return "/" + path.relative_to(ROOT_DIR).as_posix()


def resolve_screenshots(app: dict[str, Any], override: dict[str, Any], ctx: BuildContext, locale: str = "en") -> list[str]:
    screenshots: list[str] = []
    local_dir = ROOT_DIR / "assets" / "apps" / str(app["slug"]) / "screenshots"

    def gallery(directory: Path) -> list[str]:
        return [
            asset_url(path) for path in sorted(directory.glob("*"))
            if path.is_file() and path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}
        ]

    # A localized gallery is complete in itself. Never pad it with US images.
    if locale in MANUAL_LOCALES:
        localized = gallery(local_dir / locale)
        if localized:
            return localized[:5]
    screenshots.extend(gallery(local_dir))

    explicit = override.get("screenshots")
    if isinstance(explicit, list):
        for item in explicit:
            if not isinstance(item, str) or not item.strip():
                continue
            value = item.strip()
            if value.startswith(("http://", "https://")):
                screenshots.append(value)
            else:
                candidate = (ROOT_DIR / value.lstrip("/")).resolve()
                try:
                    candidate.relative_to(ROOT_DIR.resolve())
                except ValueError:
                    ctx.warn(f"Screenshot path escapes site root for {app_name(app)}: {value}")
                    continue
                if candidate.exists() and candidate.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}:
                    screenshots.append("/" + candidate.relative_to(ROOT_DIR).as_posix())
                else:
                    ctx.warn(f"Screenshot path not found for {app_name(app)}: {value}")

    if locale == "ja":
        # 日本語ページには日本のストア(ja ローカライズ済み)のスクショだけを出す。ja 未対応アプリは英語画像になるので出さない。
        api_urls = (app.get("screenshotUrlsJa") or []) + (app.get("ipadScreenshotUrlsJa") or []) if "JA" in app.get("languages", []) else []
    else:
        api_urls = (app.get("screenshotUrls") or []) + (app.get("ipadScreenshotUrls") or [])
    screenshots.extend(url for url in api_urls if isinstance(url, str) and url.startswith(("http://", "https://")))

    deduped: list[str] = []
    seen: set[str] = set()
    for screenshot in screenshots:
        if screenshot not in seen:
            seen.add(screenshot)
            deduped.append(screenshot)
    return deduped[:5]


def detail_content(app: dict[str, Any], overrides: dict[str, Any], ctx: BuildContext, locale: str = "en") -> dict[str, Any]:
    override = localized_override(app, overrides, locale)
    name = override_string(override.get("name"), app_name(app))
    tagline = override_string(override.get("short_description"), override_string(override.get("tagline"), short_description(app, overrides)))
    overview = override_list(override.get("overview"), paragraphs_from_description(app))
    audience = override_list(override.get("target_users"), override_list(override.get("audience"), generated_audience(app)))
    features = override_list(override.get("features"), generated_features(app))
    usage = override_list(override.get("how_to_use"), override_list(override.get("usage"), generated_usage(app)))
    pricing = override_string(override.get("pricing"), price_text(app, locale))
    privacy = override_string(
        override.get("privacy"),
        "This page uses App Store metadata as its source. For the current Apple privacy labels and regional availability, check the linked App Store product page.",
    )
    faq = override_faq(override.get("faq"), generated_faq(app, locale))
    meta_description = override_string(override.get("meta_description"), tagline)
    meta_description = truncate_text(meta_description, 155) or f"{name} official app page by ZEC Inc."
    screenshots = resolve_screenshots(app, override, ctx, locale)

    if not name or not tagline or not meta_description:
        raise RuntimeError(f"Generated empty SEO content for {app_name(app)}.")
    return {
        "name": name,
        "tagline": tagline,
        "overview": overview,
        "audience": audience,
        "features": features,
        "usage": usage,
        "pricing": pricing,
        "privacy": privacy,
        "faq": faq,
        "screenshots": screenshots,
        "meta_description": meta_description,
        "why": override_list(override.get("why"), []),
        "comparison": override.get("comparison") if validate_comparison("comparison", override.get("comparison"), BuildContext()) else None,
        "best_for": override_list(override.get("best_for"), []),
        "not_for": override_list(override.get("not_for"), []),
        "showcase": resolve_showcase(app, overrides, locale),
    }


def app_categories(app: dict[str, Any], overrides: dict[str, Any], ctx: BuildContext) -> list[str]:
    override = app_override_for(app, overrides)
    categories = override.get("categories", [])
    if not isinstance(categories, list):
        return []
    cleaned: list[str] = []
    for category in categories:
        if not isinstance(category, str):
            continue
        slug = slugify(category)
        if slug not in CATEGORY_DEFINITIONS:
            ctx.warn(f"Unknown category '{category}' for {app_name(app)}.")
            continue
        if slug not in cleaned:
            cleaned.append(slug)
    return cleaned


def html_list(items: list[str]) -> str:
    return "\n".join(f"            <li>{html.escape(item)}</li>" for item in items)


def html_paragraphs(items: list[str]) -> str:
    return "\n".join(f"          <p>{html.escape(item)}</p>" for item in items)


APP_STORE_STOREFRONTS = {"ja": "jp", **{code: store for code, (store, _) in MANUAL_STORES.items()}, **{code: spec["country"] for code, spec in LIGHT_LOCALES.items()}}


def app_store_url(app: dict[str, Any], locale: str = DEFAULT_LOCALE) -> str:
    url = str(app.get("trackViewUrl", "")).strip() or "https://apps.apple.com/us/developer/zec-inc/id1889726396"
    storefront = APP_STORE_STOREFRONTS.get(locale)
    if storefront:
        url = re.sub(r"(apps\.apple\.com)/[a-z]{2}/", rf"\1/{storefront}/", url, count=1)
    return url


def detail_store_url(app: dict[str, Any], base: dict[str, Any], locale: str) -> str:
    """Attribute only the two detail buttons. Keep listing and structured URLs intact."""
    url = app_store_url(app, locale)
    key = base.get("store_campaign")
    if not key or (locale not in MANUAL_LOCALES and locale not in ("ja", "en")):
        return url
    parts = urllib.parse.urlsplit(url)
    extra = [(k, v) for k, v in urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
             if k not in {"uo", "pt", "ct", "mt"}]
    params = [("pt", "128728493"), ("ct", f"a-{key}-{locale}"), ("mt", "8")]
    return parts._replace(query=urllib.parse.urlencode(params + extra)).geturl()


def icon_url(app: dict[str, Any]) -> str:
    return str(app.get("artworkUrl512") or app.get("artworkUrl100") or "").strip()


def list_icon_url(app: dict[str, Any]) -> str:
    return re.sub(r"/\d+x\d+bb\.[a-z]+$", "/128x128bb.jpg", icon_url(app))


# App Store genres mapped to Google's supported SoftwareApplication categories:
# https://developers.google.com/search/docs/appearance/structured-data/software-app
# Unknown genres omit this optional property rather than inventing a category.
APPLICATION_CATEGORIES = {
    "Book": "ReferenceApplication",
    "Books": "ReferenceApplication",
    "Business": "BusinessApplication",
    "Developer Tools": "DeveloperApplication",
    "Education": "EducationalApplication",
    "Entertainment": "EntertainmentApplication",
    "Finance": "FinanceApplication",
    "Food & Drink": "LifestyleApplication",
    "Games": "GameApplication",
    "Graphics & Design": "DesignApplication",
    "Health & Fitness": "HealthApplication",
    "Lifestyle": "LifestyleApplication",
    "Medical": "HealthApplication",
    "Music": "MultimediaApplication",
    "Navigation": "TravelApplication",
    "News": "ReferenceApplication",
    "Photo & Video": "MultimediaApplication",
    "Productivity": "UtilitiesApplication",
    "Reference": "ReferenceApplication",
    "Shopping": "ShoppingApplication",
    "Social Networking": "SocialNetworkingApplication",
    "Sports": "SportsApplication",
    "Travel": "TravelApplication",
    "Utilities": "UtilitiesApplication",
    "Weather": "UtilitiesApplication",
}


def json_ld(app: dict[str, Any], content: dict[str, Any], locale: str, crumbs: list[tuple[str, str]] | None = None) -> str:
    offer_price = jp_price(app) if locale == "ja" else app.get("price")
    currency = "JPY" if locale == "ja" else app.get("currency") or "USD"
    if locale in MANUAL_LOCALES:
        currency = MANUAL_STORES[locale][1]
        # Never convert a paid US download into the same number in another currency.
        offer_price = 0 if offer_price in (0, 0.0, "0") else None
    app_node: dict[str, Any] = {
        "@type": "SoftwareApplication",
        "name": content["name"],
        "description": content["meta_description"],
        "operatingSystem": "iOS",
    }
    if offer_price not in (None, ""):
        app_node["offers"] = {
            "@type": "Offer",
            "price": "0" if offer_price == 0 else str(offer_price),
            "priceCurrency": currency,
            "url": app_store_url(app, locale),
        }
    app_node.update({
        "url": page_url(app, locale),
        "inLanguage": HTML_LANG.get(locale, locale),
        "downloadUrl": app_store_url(app, locale),
    })
    category = APPLICATION_CATEGORIES.get(app.get("primaryGenreName"))
    if category:
        app_node["applicationCategory"] = category
    if icon_url(app):
        app_node["image"] = icon_url(app)
    version, date = release_info(app, locale)
    if version:
        app_node["softwareVersion"] = version
    if date:
        app_node["dateModified"] = date
    if app.get("contentAdvisoryRating"):
        app_node["contentRating"] = str(app["contentAdvisoryRating"])

    graph: list[dict[str, Any]] = [app_node]
    if content["faq"]:
        graph.append(
            {
                "@type": "FAQPage",
                "mainEntity": [
                    {
                        "@type": "Question",
                        "name": item["question"],
                        "acceptedAnswer": {"@type": "Answer", "text": item["answer"]},
                    }
                    for item in content["faq"]
                ],
            }
        )
    if crumbs:
        graph.append(
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": i + 1, "name": name, "item": url}
                    for i, (name, url) in enumerate(crumbs)
                ],
            }
        )
    return json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False, indent=2)


def base_css() -> str:
    return """
    :root {
      --bg: #f5f8ff;
      --surface: #ffffff;
      --soft: #f8fbff;
      --text: #1e293b;
      --muted: #64748b;
      --line: #e2e8f0;
      --accent: #2563eb;
      --header: #2c3e50;
    }

    * { box-sizing: border-box; }

    body {
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Hiragino Sans", "Noto Sans JP", "Segoe UI", sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.7;
    }

    header { background: var(--header); color: #ffffff; padding: 20px; }
    .topbar, main, footer { max-width: 920px; margin: 0 auto; }
    .topbar { display: flex; justify-content: space-between; align-items: center; gap: 16px; flex-wrap: wrap; }
    .brand { font-weight: 600; }
    a { color: var(--accent); }
    .topbar a { color: #ffffff; text-decoration: none; }
    .topbar a:hover, a:hover { text-decoration: underline; }
    main { padding: 44px 20px; }
    .hero, .section { background: var(--surface); border: 1px solid var(--line); border-radius: 12px; padding: 28px; box-shadow: 0 10px 30px rgba(37, 99, 235, 0.06); }
    .hero { display: grid; grid-template-columns: auto 1fr; gap: 22px; align-items: center; }
    .app-icon { width: 96px; height: 96px; border-radius: 22px; border: 1px solid rgba(226, 232, 240, 0.9); box-shadow: 0 8px 22px rgba(15, 23, 42, 0.1); }
    h1 { margin: 0 0 8px; font-size: 34px; line-height: 1.2; letter-spacing: 0; }
    .tagline { margin: 0 0 18px; color: var(--muted); font-size: 17px; }
    .actions, .app-actions, .category-links { display: flex; gap: 12px; flex-wrap: wrap; }
    .button, .app-link { display: inline-flex; align-items: center; justify-content: center; min-height: 40px; padding: 0 14px; border-radius: 8px; border: 1px solid var(--line); background: #ffffff; text-decoration: none; font-weight: 600; }
    .button.primary, .app-link.primary { background: var(--accent); border-color: var(--accent); color: #ffffff; }
    .section { margin-top: 18px; }
    h2 { margin: 0 0 14px; font-size: 22px; color: var(--header); }
    p { margin: 0 0 12px; }
    ul, ol { margin: 0; padding-left: 1.25em; }
    .app-grid, .screenshots { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 14px; }
    .app-mini-card, .screenshot { margin: 0; background: var(--soft); border: 1px solid var(--line); border-radius: 10px; padding: 14px; }
    .app-mini-card h2, .app-mini-card h3 { margin: 0 0 6px; font-size: 18px; line-height: 1.3; }
    .app-mini-card p { color: var(--muted); font-size: 14px; }
    .mini-icon { width: 56px; height: 56px; border-radius: 12px; margin-bottom: 10px; }
    .screenshot img { display: block; width: 100%; height: auto; border-radius: 8px; }
    details { border-top: 1px solid var(--line); padding: 14px 0; }
    details:first-child { border-top: 0; }
    summary { cursor: pointer; font-weight: 600; }
    .meta { color: var(--muted); font-size: 14px; }
    footer { padding: 0 20px 40px; color: var(--muted); font-size: 14px; }
    .footer { border-top: 1px solid var(--line); padding-top: 16px; }
    @media (max-width: 640px) {
      main { padding-top: 28px; }
      .hero { grid-template-columns: 1fr; padding: 22px; }
      .section { padding: 22px; }
      h1 { font-size: 30px; }
    }
"""


def render_head(
    title: str,
    description: str,
    canonical: str,
    og_image: str = "",
    alternates: list[tuple[str, str]] | None = None,
) -> str:
    title = title.strip() or "ZEC Apps"
    description = truncate_text(description, 155) or "Official ZEC Apps page."
    image_meta = f'  <meta property="og:image" content="{html.escape(og_image, quote=True)}">\n' if og_image else ""
    alternate_meta = "".join(
        f'  <link rel="alternate" hreflang="{html.escape(hreflang, quote=True)}" href="{html.escape(href, quote=True)}">\n'
        for hreflang, href in (alternates or [])
    )
    return f"""  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{html.escape(title)}</title>
  <meta name="description" content="{html.escape(description, quote=True)}">
  <link rel="canonical" href="{html.escape(canonical, quote=True)}">
{alternate_meta}  <link rel="icon" href="/favicon.svg" type="image/svg+xml">
  <meta property="og:type" content="website">
  <meta property="og:site_name" content="ZEC Apps">
  <meta property="og:title" content="{html.escape(title, quote=True)}">
  <meta property="og:description" content="{html.escape(description, quote=True)}">
  <meta property="og:url" content="{html.escape(canonical, quote=True)}">
{image_meta}"""


def render_shell(
    title: str,
    description: str,
    canonical: str,
    body: str,
    og_image: str = "",
    lang: str = "en",
    json_payload: str = "",
    alternates: list[tuple[str, str]] | None = None,
    lang_links: list[tuple[str, str, str]] | None = None,
    has_clip: bool = False,
) -> str:
    json_block = ""
    if json_payload:
        json_block = f"""  <script type="application/ld+json">
{json_payload.replace("</", "<\\/")}
  </script>
"""
    strings = ui_strings(lang)
    nav_items = [
        f'<a href="{html.escape(apps_index_href(lang), quote=True)}">{html.escape(str(strings["apps_nav"]))}</a>'
    ]
    languages = [
        f'<a href="{html.escape(href)}" lang="{code}" hreflang="{code}">{html.escape(label)}</a>'
        for href, label, code in lang_links or []
    ]
    header, footer = SITE_HEADER, SITE_FOOTER
    if lang == "ja":
        header = '<a class="skip-link" href="#main">本文へ</a>\n' + header.replace('aria-label="Primary"', 'aria-label="メイン"')
        footer = footer.replace('aria-label="Footer"', 'aria-label="フッター"')
        body = body.replace("<main", '<main id="main" tabindex="-1"', 1)
        if languages:
            nav_items.append('<details><summary>言語</summary>' + " ".join(languages) + '</details>')
    else:
        nav_items.insert(0, f'<a href="/en/">{html.escape(str(strings.get("home_nav", "Home")))}</a>')
        if lang in MANUAL_LOCALES:
            header = header.replace('aria-label="Primary"', (
                f'aria-label="{strings["primary"]}" data-light="{strings["light"]}" data-dark="{strings["dark"]}"'
            ))
            footer = footer.replace('aria-label="Footer"', f'aria-label="{strings["footer"]}"')
            footer = footer.replace('href="/apps/"', f'href="{apps_index_href(lang)}"')
            for label in ("Apps", "Works", "Privacy", "Support"):
                key = "apps_nav" if label == "Apps" else label.lower()
                footer = footer.replace(f">{label}<", f">{strings[key]}<")
            if languages:
                nav_items.append(f'<details><summary>{strings["language"]}</summary>' + " ".join(languages) + '</details>')
        else:
            if languages:
                label = {"zh-hans": "语言", "zh-hant": "語言", "ko": "언어"}.get(lang, "Language")
                nav_items.append(f'<details><summary>{label}</summary>' + " ".join(languages) + '</details>')
    nav_html = "\n        ".join(nav_items)
    theme_version = "20261226d" if lang in MANUAL_LOCALES else "20261226c"
    css_version = "20261229c" if has_clip else "20261229a"
    clip_script = '  <script src="/assets/clip.js?v=20261229c" defer></script>\n' if has_clip else ""
    return f"""<!DOCTYPE html>
<html lang="{html.escape(HTML_LANG.get(lang, lang))}">
<head>
{render_head(title, description, canonical, og_image, alternates)}{json_block}  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link rel="stylesheet" href="{FONTS_CSS}">
  <link rel="stylesheet" href="/assets/site.css?v={css_version}">
  <script src="/assets/theme.js?v={theme_version}"></script>
{clip_script}</head>
<body>
{header.replace("{nav}", nav_html)}
{body}
{footer}
</body>
</html>
"""


def detail_link_label(app: dict[str, Any], overrides: dict[str, Any], locale: str = DEFAULT_LOCALE) -> str:
    name = display_name(app, overrides, locale)
    purpose = short_description(app, overrides, locale)
    return f"{name} — {purpose}"


def render_cards(apps: list[dict[str, Any]], overrides: dict[str, Any]) -> str:
    lines = [START_MARKER]
    for app in listing_apps(apps, overrides, DEFAULT_LOCALE):
        name = render_label(display_name(app, overrides))
        alt = html.escape(f"{display_name(app, overrides)} app icon", quote=True)
        desc = html.escape(short_description(app, overrides))
        url = html.escape(app_store_url(app), quote=True)
        detail_url = html.escape(f"{app['slug']}/", quote=True)
        img = list_icon_url(app)
        icon_html = ""
        if img:
            icon_html = f'<img class="app-icon" src="{html.escape(img, quote=True)}" alt="{alt}" width="64" height="64" loading="lazy">'
        lines.extend(
            [
                '        <article class="app-card">',
                '          <div class="app-card-main">',
                "            " + small_picture(img, icon_html) if img else "",
                '            <div class="app-copy">',
                f'              <h2><a href="{detail_url}">{name}</a></h2>',
                f"              <p>{desc}</p>",
                "            </div>",
                "          </div>",
                '          <div class="app-actions">',
                f'            <a class="app-link primary" href="{detail_url}">{render_label(detail_link_label(app, overrides))}</a>',
                f'            <a class="app-link" href="{url}">App Store →</a>',
                "          </div>",
                "        </article>",
                "",
            ]
        )
    if lines[-1] == "":
        lines.pop()
    lines.append(f"      {END_MARKER}")
    return "\n".join(lines)



RELATED_BY_CATEGORY: dict[str, list[dict[str, Any]]] = {}
APP_CATEGORY_CACHE: dict[str, list[str]] = {}


def home_href(locale: str) -> str:
    return "/en/" if locale == DEFAULT_LOCALE or locale in MANUAL_LOCALES else "/"


def screenshot_size(url: str) -> tuple[int, int] | None:
    match = re.search(r"/(\d+)x(\d+)(?:bb|sr)?\.(?:jpg|jpeg|png|webp)$", url)
    if match:
        return int(match.group(1)), int(match.group(2))
    return None


def large_screenshot_url(url: str) -> str:
    parts = urllib.parse.urlsplit(url)
    if not (parts.hostname or "").endswith(".mzstatic.com"):
        return url
    size = screenshot_size(parts.path)
    if not size:
        return url
    dimensions = "2796x1290bb" if size[0] > size[1] else "1290x2796bb"
    path = parts.path.rsplit("/", 1)[0] + "/" + dimensions + "." + parts.path.rsplit(".", 1)[1]
    return parts._replace(path=path).geturl()


def small_picture(url: str, image: str) -> str:
    """Keep the original img as fallback for unsupported or failed WebP requests."""
    parts = urllib.parse.urlsplit(url)
    if not (parts.hostname or "").endswith(".mzstatic.com"):
        return image
    path = re.sub(r"/(128x128|320x480|360x480)bb\.(?:jpe?g|png)$", r"/\1bb.webp", parts.path)
    if path == parts.path:
        return image
    webp = html.escape(parts._replace(path=path).geturl())
    return f'<picture class="small-picture"><source type="image/webp" srcset="{webp}">{image}</picture>'


def render_clip(clip: dict[str, str], locale: str) -> str:
    if (not isinstance(clip, dict) or not isinstance(clip.get("name"), str)
            or not re.fullmatch(r"[a-z0-9-]+", clip["name"])
            or not isinstance(clip.get("label"), str) or not clip["label"].strip()):
        raise ValueError(f"Expected clip name and localized label for {locale}")
    stem = f"/assets/clips/{clip['name']}-{locale}"
    for suffix in (".mp4", ".jpg"):
        if not (ROOT_DIR / (stem + suffix).lstrip("/")).is_file():
            raise ValueError(f"Missing clip asset: {stem}{suffix}")
    return (
        f'<video class="clip" data-src="{stem}.mp4" data-poster="{stem}.jpg" '
        'width="1080" height="1350" muted autoplay loop playsinline controls preload="none" '
        f'loading="lazy" aria-label="{html.escape(clip["label"])}"></video>'
    )


def render_screenshot_strip(
    urls: list[str], alt: str, locale: str, clip: str = "",
) -> str:
    if not urls and not clip:
        return ""
    strings = ui_strings(locale)
    heading = html.escape(strings["screenshots"])
    figures = []
    if clip:
        figures.append(f'        {clip}')
        if urls:
            # Keep the original linked still available without JavaScript.
            first, *urls = urls
            figures.append(
                f'        <noscript><figure class="shot"><a href="{html.escape(large_screenshot_url(first))}">'
                f'<img src="{html.escape(first)}" alt="{html.escape(alt)}" loading="lazy"></a></figure></noscript>'
            )
    for index, url in enumerate(urls, 1):
        size = screenshot_size(url)
        dims = f' width="{size[0]}" height="{size[1]}"' if size else ""
        label = f"{strings['enlarge']} — {alt} {index} / {len(urls)}"
        image = f'<img src="{html.escape(url)}" alt="{html.escape(alt)}"{dims} loading="lazy" decoding="async">'
        figures.append(
            f'        <figure class="shot"><a href="{html.escape(large_screenshot_url(url))}" aria-label="{html.escape(label)}">'
            f'{small_picture(url, image)}</a></figure>'
        )
    return f"""
    <section class="shots" aria-label="{heading}">
      <h2 class="visually-hidden">{heading}</h2>
      <div class="shot-strip">
{chr(10).join(figures)}
      </div>
      <dialog class="shot-viewer" aria-label="{heading}" aria-describedby="shot-position">
        <button type="button" class="shot-close" aria-label="{html.escape(strings['close'])}" autofocus>×</button>
        <div class="shot-stage"></div>
        <div class="shot-controls">
          <button type="button" class="shot-prev" aria-label="{html.escape(strings['previous'])}">‹</button>
          <span id="shot-position" role="status" aria-atomic="true"></span>
          <button type="button" class="shot-next" aria-label="{html.escape(strings['next'])}">›</button>
        </div>
      </dialog>
    </section>
    <script src="/assets/shots.js?v=20261226c" defer></script>
"""


def fact_chips(app: dict[str, Any], locale: str, categories: list[str]) -> str:
    strings = ui_strings(locale)
    chips: list[str] = []
    if locale != "ja":
        if app.get("price") in (0, 0.0, "0"):
            chips.append(html.escape(str(strings["chip_free"])))
        elif locale not in MANUAL_LOCALES and app.get("formattedPrice"):
            chips.append(html.escape(str(app["formattedPrice"])))
    devices = " ".join(app.get("supportedDevices") or [])
    has_ipad = "iPad" in devices
    has_iphone = "iPhone" in devices or not devices
    if has_iphone:
        chips.append(html.escape(str(strings["chip_both"] if has_ipad else strings["chip_iphone"])))
    languages = {code for code in app.get("languages", []) if code}
    # Apple folds zh-Hans and zh-Hant into one "ZH" code.
    language_count = len(languages) + (1 if "ZH" in languages else 0)
    if language_count > 1:
        chips.append(html.escape(str(strings["chip_languages"]).format(n=language_count)))
    items = [f'<li class="chip">{chip}</li>' for chip in chips]
    for slug in categories:
        title = category_definition(slug, locale)["title"]
        items.append(f'<li class="chip chip-link"><a href="{html.escape(category_href(slug, locale), quote=True)}">{html.escape(title)}</a></li>')
    if not items:
        return ""
    return f'        <ul class="chips" aria-label="{html.escape(str(strings["highlights"]), quote=True)}">' + "".join(items) + "</ul>"


def render_breadcrumb(crumbs: list[tuple[str, str]], locale: str) -> str:
    strings = ui_strings(locale)
    parts = []
    for i, (name, href) in enumerate(crumbs):
        if i == len(crumbs) - 1:
            parts.append(f'<li aria-current="page">{html.escape(name)}</li>')
        else:
            parts.append(f'<li><a href="{html.escape(href, quote=True)}">{html.escape(name)}</a></li>')
    return f'    <nav class="crumbs" aria-label="{html.escape(str(strings["breadcrumb"]), quote=True)}"><ol>{"".join(parts)}</ol></nav>'


LEAD_DELIMITERS = ("、", "。", "：", " - ", ": ", ", ")


def emphasize_lead(text: str) -> str:
    positions = [text.find(d) for d in LEAD_DELIMITERS if text.find(d) > 0]
    if positions:
        cut = min(positions)
        lead = text[:cut]
        if len(lead) >= 4 and len(lead) <= 0.45 * len(text):
            return f"<strong>{html.escape(lead)}</strong>{html.escape(text[cut:])}"
    return html.escape(text)


CHECK_SVG = '<svg class="tick" viewBox="0 0 20 20" aria-hidden="true"><path d="M5 10.5l3.2 3.2L15 7" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>'


def app_guides(app: dict[str, Any], overrides: dict[str, Any], locale: str) -> list[dict[str, str]]:
    """使い方のガイド(/guides/...)の一覧。英語は overrides 直下、ほかの言語は locales[locale] にあるものだけ
    (英語の記事を他言語ページに混ぜない)。旧形式 guide_url/guide_title は1本目として読む。"""
    base = app_override_for(app, overrides)
    source = base if locale == DEFAULT_LOCALE else ((base.get("locales") or {}).get(locale) or {})
    guides: list[dict[str, str]] = []
    if isinstance(source.get("guide_url"), str) and isinstance(source.get("guide_title"), str) \
            and source["guide_url"].strip() and source["guide_title"].strip():
        guides.append({"url": source["guide_url"].strip(), "title": source["guide_title"].strip()})
    for item in source.get("guides") or []:
        if not isinstance(item, dict) or not isinstance(item.get("url"), str) or not isinstance(item.get("title"), str):
            continue
        url, title = item["url"].strip(), item["title"].strip()
        if url and title and all(url != seen["url"] for seen in guides):
            guides.append({"url": url, "title": title})
    return guides


def render_guides(guides: list[dict[str, str]], strings: dict[str, Any]) -> str:
    """FAQ の直下に置く「使い方のガイド」欄。記事はすべて並べる。"""
    if not guides:
        return ""
    items = "\n".join(
        f'        <li><a href="{html.escape(item["url"], quote=True)}">{render_label(item["title"])}</a></li>'
        for item in guides
    )
    return f'''    <section class="block app-guide" aria-labelledby="guide-heading">
      <h2 id="guide-heading">{render_label(str(strings["guides"]))}</h2>
      <ul class="guide-list">
{items}
      </ul>
    </section>
'''


def render_related(app: dict[str, Any], overrides: dict[str, Any], locale: str, categories: list[str]) -> str:
    strings = ui_strings(locale)
    seen = {str(app.get("slug"))}
    picks: list[dict[str, Any]] = []
    for slug in categories:
        for other in RELATED_BY_CATEGORY.get(slug, []):
            key = str(other.get("slug"))
            if key in seen or locale not in app_locales(other, overrides):
                continue
            seen.add(key)
            picks.append(other)
            if len(picks) == 3:
                break
        if len(picks) == 3:
            break
    if not picks:
        return ""
    cards = []
    for other in picks:
        name = display_name(other, overrides, locale)
        img = list_icon_url(other)
        icon = f'<img src="{html.escape(img, quote=True)}" alt="" width="56" height="56" loading="lazy">' if img else ""
        desc = short_description(other, overrides, locale)
        cards.append(
            f'        <a class="related-card" href="{html.escape(page_href(other, locale), quote=True)}">{small_picture(img, icon)}'
            f'<span><h3>{render_label(name)}</h3><p>{html.escape(truncate_text(desc, 80))}</p></span></a>'
        )
    return f"""
    <section class="block">
      <h2>{render_label(str(strings['related']))}</h2>
      <div class="related">
{chr(10).join(cards)}
      </div>
    </section>
"""


def render_showcase(content: dict[str, Any]) -> str:
    showcase = content.get("showcase")
    if not showcase:
        return ""
    cards = []
    for item in showcase["items"]:
        image = ""
        if item.get("image"):
            src = "/" + item["image"].lstrip("/")
            image = f'<img src="{html.escape(src, quote=True)}" alt="" loading="lazy" decoding="async">'
        cards.append(
            f'        <li class="show-card">{image}<h3>{render_label(item["title"])}</h3><p>{html.escape(item["text"])}</p></li>'
        )
    lead = f'      <p class="lead">{html.escape(showcase["lead"])}</p>\n' if showcase.get("lead") else ""
    return f'''
    <section class="block showcase" aria-labelledby="showcase-heading">
      <h2 id="showcase-heading">{render_label(showcase['title'])}</h2>
{lead}      <ul class="show-grid">
{chr(10).join(cards)}
      </ul>
    </section>
'''


def render_why(content: dict[str, Any], strings: dict[str, Any]) -> str:
    if not content["why"]:
        return ""
    return f'''    <section class="block prose" aria-labelledby="why-heading">
      <h2 id="why-heading">{render_label(strings['why'])}</h2>
{html_paragraphs(content['why'])}
    </section>
'''


def render_comparison(content: dict[str, Any], strings: dict[str, Any]) -> str:
    comparison = content["comparison"]
    if not comparison or not comparison["rows"]:
        return ""
    rows = []
    for row in comparison["rows"]:
        cells = [f'          <th scope="row" role="rowheader">{render_label(row["option"])}</th>']
        for key in ("good_at", "trade_off"):
            cells.append(
                f'          <td role="cell"><span class="comparison-label" aria-hidden="true">'
                f'{render_label(strings[key])}</span>{render_label(row[key])}</td>'
            )
        rows.append('        <tr role="row">\n' + '\n'.join(cells) + '\n        </tr>')
    date = datetime.strptime(comparison["checked_on"], "%Y-%m-%d")
    date_label = strings["checked_on"].format(year=date.year, month=date.month, day=date.day)
    headings = ''.join(f'<th scope="col" role="columnheader">{html.escape(strings[key])}</th>' for key in ("option", "good_at", "trade_off"))
    return f'''
    <section class="block comparison" aria-labelledby="comparison-heading">
      <h2 id="comparison-heading">{render_label(strings['comparison'])}</h2>
      <p>{html.escape(comparison['intro'])}</p>
      <table class="comparison-table" role="table" aria-labelledby="comparison-heading">
        <thead role="rowgroup"><tr role="row">{headings}</tr></thead>
        <tbody role="rowgroup">
{chr(10).join(rows)}
        </tbody>
      </table>
      <p>{html.escape(comparison['summary'])}</p>
      <p class="meta"><time datetime="{comparison['checked_on']}">{html.escape(date_label)}</time></p>
    </section>
'''


def render_suitability(content: dict[str, Any], strings: dict[str, Any]) -> str:
    groups = []
    for key in ("best_for", "not_for"):
        if content[key]:
            groups.append(f'''      <h3>{render_label(strings[key])}</h3>
      <ul class="audience-grid">
{html_list(content[key])}
      </ul>''')
    if not groups:
        return ""
    return f'''
    <section class="block suitability" aria-labelledby="suitability-heading">
      <h2 id="suitability-heading">{render_label(strings['suitability'])}</h2>
{chr(10).join(groups)}
    </section>
'''


def has_category_page(slug: str, locale: str) -> bool:
    # Only link curated categories. A two-app directory needs no extra landing pages.
    if locale not in MANUAL_LOCALES:
        return True
    return locale in {
        "photo-memory": {"es"},
        "tap-tools": {"es", "fr", "de"},
        "productivity": {"es", "fr", "de"},
    }.get(slug, set())


def render_detail_page(app: dict[str, Any], overrides: dict[str, Any], ctx: BuildContext, locale: str = "en") -> str:
    content = detail_content(app, overrides, ctx, locale)
    strings = ui_strings(locale)
    # 任意: アプリ専用サイトがあれば、その導線を足す（overrides の site_url。ロケール別も可）
    _site_url = localized_override(app, overrides, locale).get('site_url')
    site_button = (
        f'<a class="button" href="{html.escape(str(_site_url), quote=True)}">'
        f'{html.escape(str(strings.get("official_site", "Official site")))}</a>\n          '
    ) if _site_url else ''
    # 任意: 会社HPのガイド(/guides/...)への導線。ヒーローのボタンは1本目、FAQ の下の欄には全部並べる(app_guides)。
    _base = app_override_for(app, overrides)
    copy = _base if locale == DEFAULT_LOCALE else ((_base.get("locales") or {}).get(locale) or {})
    guides = app_guides(app, overrides, locale)
    if guides:
        site_button += (
            f'<a class="button" href="{html.escape(guides[0]["url"], quote=True)}">'
            f'{render_label(guides[0]["title"])}</a>\n          '
        )
    guide_card = render_guides(guides, strings)
    locales = app_locales(app, overrides)
    alternates = hreflang_alternates(locales, lambda loc: page_url(app, loc))
    lang_links = language_links(locales, locale, lambda loc: page_href(app, loc))
    title = f"{override_string(copy.get('page_title'), content['name'])} | ZEC Apps"
    heading = override_string(copy.get("page_heading"), content["name"])
    tagline = override_string(copy.get("tagline"), content["tagline"])
    canonical = page_url(app, locale)
    img = icon_url(app)
    screenshot_alt = str(strings["screenshot_alt"]).format(name=content["name"])
    # Only use a clip explicitly configured for this language.
    clip = render_clip(copy["clip"], locale) if copy.get("clip") else ""
    strip = render_screenshot_strip(
        content["screenshots"], screenshot_alt, locale, clip,
    )
    all_categories = APP_CATEGORY_CACHE.get(str(app.get("slug")), [])
    categories = [slug for slug in all_categories if has_category_page(slug, locale)]
    crumbs = [(str(strings["home_nav"]), home_href(locale)), (str(strings["apps_nav"]), apps_index_href(locale))]
    if categories:
        crumbs.append((category_definition(categories[0], locale)["title"], category_href(categories[0], locale)))
    crumbs.append((content["name"], page_href(app, locale)))
    store = html.escape(detail_store_url(app, _base, locale), quote=True)
    overview = content["overview"]
    overview_html = ""
    if overview:
        overview_html = f'      <p class="lead-para">{html.escape(overview[0])}</p>\n' + "\n".join(
            f"      <p>{html.escape(item)}</p>" for item in overview[1:]
        )
    intro_section = render_why(content, strings) if content["why"] else f'''    <section class="block prose">
      <h2>{render_label(str(strings['overview']))}</h2>
{overview_html}
    </section>
'''
    features_html = "\n".join(f'        <li>{CHECK_SVG}<span>{emphasize_lead(item)}</span></li>' for item in content["features"])
    audience_html = "\n".join(f"        <li>{html.escape(item)}</li>" for item in content["audience"])
    audience_section = f'''    <section class="block">
      <h2>{render_label(str(strings['audience']))}</h2>
      <ul class="audience-grid">
{audience_html}
      </ul>
    </section>
'''
    new_sections = any(content[key] for key in OPTIONAL_DETAIL_FIELDS)
    suitability_section = render_suitability(content, strings)
    usage_html = "\n".join(f"        <li><span>{html.escape(item)}</span></li>" for item in content["usage"])
    faq_html = "\n".join(
        f"""        <details>
          <summary>{render_label(item['question'])}</summary>
          <p>{html.escape(item['answer'])}</p>
        </details>"""
        for item in content["faq"]
    )
    icon_alt = str(strings["icon_alt"]).format(name=content["name"])
    open_label = str(strings["open_on_app_store"]).format(name=content["name"])
    updated = "" if locale in MANUAL_LOCALES else f"      {render_updated(app, locale)}"
    body = f"""
  <main class="detail">
{render_breadcrumb(crumbs, locale)}
    <section class="hero">
      {f'<img class="app-icon" src="{html.escape(img, quote=True)}" alt="{html.escape(icon_alt, quote=True)}" width="96" height="96">' if img else ''}
      <div>
        <h1>{render_label(heading)}</h1>
        <p class="tagline">{render_units(tagline)}</p>
        <div class="actions">
          <a class="button primary" href="{store}">{html.escape(jp_store_label(app) if locale == "ja" else strings['view_on_app_store'])}</a>
          {site_button}<a class="button" href="{html.escape(apps_index_href(locale), quote=True)}">{html.escape(str(strings['all_apps']))}</a>
        </div>
{fact_chips(app, locale, categories)}
      </div>
    </section>
{strip}
{render_showcase(content)}{intro_section}
    <section class="block">
      <h2>{render_label(str(strings['features']))}</h2>
      <ul class="feature-grid">
{features_html}
      </ul>
    </section>

{'' if new_sections else audience_section}
    <section class="block">
      <h2>{render_label(str(strings['usage']))}</h2>
      <ol class="steps">
{usage_html}
      </ol>
    </section>
{render_comparison(content, strings)}{(suitability_section or audience_section) if new_sections else ''}
    <div class="info-pair">
      <section class="info-card">
        <h2>{render_label(str(strings['pricing']))}</h2>
        <p>{render_label(content['pricing'])}</p>
        <p class="meta">{render_label(str(strings['pricing_note']))}</p>
      </section>
      <section class="info-card">
        <h2>{render_label(str(strings['privacy']))}</h2>
        <p>{html.escape(content['privacy'])}</p>
      </section>
    </div>

    <section class="block faq">
      <h2>{render_label(str(strings['faq']))}</h2>
{faq_html}
    </section>
{guide_card}{render_related(app, overrides, locale, all_categories)}
    <section class="cta">
      <h2>{render_label(str(strings['app_store']))}</h2>
      <a class="button primary big" href="{store}">{render_label(open_label)}</a>
{updated}
    </section>
  </main>
"""
    return render_shell(
        title,
        content["meta_description"],
        canonical,
        body,
        img,
        locale,
        json_ld(app, content, locale, [(name, SITE_ORIGIN + href) for name, href in crumbs]),
        alternates,
        lang_links,
        has_clip=bool(clip),
    )


def light_paragraphs(app: dict[str, Any], locale: str, limit: int = 3) -> list[str]:
    listing = app if locale == "ja" else app.get("l10n", {}).get(locale, {})
    name = str(listing.get("trackName", "")).strip()
    parts = [clean_text(part) for part in re.split(r"\n\s*\n", str(listing.get("description", ""))) if clean_text(part)]
    return [part for part in parts if part.casefold() != name.casefold()][:limit]


def light_short_description(app: dict[str, Any], locale: str) -> str:
    for paragraph in light_paragraphs(app, locale):
        sentences = [part.strip() for part in re.split(r"(?<=[。！？.!?])\s*", paragraph) if part.strip()]
        for sentence in sentences:
            if len(sentence) >= 18:
                return truncate_text(sentence, 110)
    return display_name(app, {}, locale)


def render_light_detail_page(app: dict[str, Any], overrides: dict[str, Any], locale: str) -> str:
    """Use the local listing as fallback, never inheriting English editorial copy."""
    strings = ui_strings(locale)
    listing = app if locale == "ja" else app["l10n"][locale]
    name = display_name(app, overrides, locale)
    copy = app_override_for(app, overrides).get("locales", {}).get(locale, {})
    title = override_string(copy.get("page_title"), name)
    heading = override_string(copy.get("page_heading"), name)
    tagline = override_string(copy.get("tagline"), light_short_description(app, locale))
    overview = override_list(copy.get("overview"), light_paragraphs(app, locale))
    store_note = strings["store_note"]
    if copy.get("overview") or copy.get("tagline"):
        store_note = strings.get("edited_store_note", store_note)
    screenshots = listing.get("screenshotUrls", [])[:5]
    locales = app_locales(app, overrides)
    alternates = hreflang_alternates(locales, lambda loc: page_url(app, loc))
    lang_links = language_links(locales, locale, lambda loc: page_href(app, loc))
    img = icon_url(app)
    store_url = app_store_url(app, locale)
    icon_alt = str(strings["icon_alt"]).format(name=name)
    screenshot_alt = str(strings["screenshot_alt"]).format(name=name)
    crumbs = [(str(strings["home_nav"]), home_href(locale)), (str(strings["apps_nav"]), apps_index_href(locale)), (name, page_href(app, locale))]
    overview_html = ""
    if overview:
        overview_html = f'      <p class="lead-para">{html.escape(overview[0])}</p>\n' + "\n".join(f"      <p>{html.escape(item)}</p>" for item in overview[1:])
    body = f"""
  <main class="detail">
{render_breadcrumb(crumbs, locale)}
    <section class="hero">
      {f'<img class="app-icon" src="{html.escape(img, quote=True)}" alt="{html.escape(icon_alt, quote=True)}" width="96" height="96">' if img else ''}
      <div>
        <h1>{render_label(heading)}</h1>
        <p class="tagline">{render_units(tagline)}</p>
        <div class="actions">
          <a class="button primary" href="{html.escape(store_url, quote=True)}">{html.escape(jp_store_label(app) if locale == "ja" else strings['view_on_app_store'])}</a>
          <a class="button" href="{html.escape(apps_index_href(locale), quote=True)}">{html.escape(str(strings['all_apps']))}</a>
        </div>
{fact_chips(app, locale, [])}
      </div>
    </section>
{render_screenshot_strip(screenshots, screenshot_alt, locale)}
    <section class="block prose">
      <h2>{render_label(str(strings['overview']))}</h2>
{overview_html}
    </section>
{render_guides(app_guides(app, overrides, locale), strings)}
    <section class="cta">
      <h2>{render_label(str(strings['store_note_heading']))}</h2>
      <p>{render_label(str(store_note))}</p>
      <a class="button primary big" href="{html.escape(store_url, quote=True)}">{render_label(str(strings['open_on_app_store']).format(name=name))}</a>
      {render_updated(app, locale)}
    </section>
  </main>
"""
    description = override_string(copy.get("meta_description"), truncate_text(tagline, 120))
    content = {"name": name, "meta_description": truncate_text(description, 155), "faq": []}
    return render_shell(
        f"{title} | ZEC Apps",
        content["meta_description"],
        page_url(app, locale),
        body,
        img,
        locale,
        json_ld(app, content, locale, [(n, SITE_ORIGIN + h) for n, h in crumbs]),
        alternates,
        lang_links,
    )


def render_app_mini_card(app: dict[str, Any], overrides: dict[str, Any], locale: str = DEFAULT_LOCALE) -> str:
    strings = ui_strings(locale)
    localized_name = display_name(app, overrides, locale)
    icon_alt = "" if locale == "ja" else str(strings["icon_alt"]).format(name=localized_name)
    img = list_icon_url(app)
    icon = f'<img class="mini-icon" src="{html.escape(img, quote=True)}" alt="{html.escape(icon_alt, quote=True)}" width="56" height="56" loading="lazy">' if img else ""
    icon = small_picture(img, icon)
    # An app without a page in this language (e.g. a new app before its ja text is written) links to the English page.
    link_locale = locale if locale in app_locales(app, overrides) else DEFAULT_LOCALE
    detail_href = html.escape(page_href(app, link_locale), quote=True)
    if locale == "ja":
        name = render_label(localized_name)
        label = html.escape(jp_store_label(app))
        lang_attr = ' hreflang="en"' if link_locale == "en" else ""
        desc_lang = ' lang="en"' if link_locale == "en" else ""
        title = f'<span lang="en">{name}</span><span class="phrase">（英語）</span>' if link_locale == "en" else name
        return f"""        <article class="app-mini-card">
          {icon}
          <h3><a href="{detail_href}"{lang_attr}>{title}</a></h3>
          <p{desc_lang}>{html.escape(short_description(app, overrides, locale))}</p>
          <div class="app-actions">
            <a class="app-link" href="{html.escape(app_store_url(app, locale))}" aria-label="{label}　{html.escape(localized_name)}">{label}</a>
          </div>
        </article>"""
    return f"""        <article class="app-mini-card">
          {icon}
          <h2><a href="{detail_href}">{render_label(localized_name)}</a></h2>
          <p>{html.escape(short_description(app, overrides, locale))}</p>
          <div class="app-actions">
            <a class="app-link primary" href="{detail_href}">{render_label(detail_link_label(app, overrides, link_locale))}</a>
            <a class="app-link" href="{html.escape(app_store_url(app, locale), quote=True)}">{html.escape(str(strings['app_store_link']))}</a>
          </div>
        </article>"""


def category_definition(slug: str, locale: str) -> dict[str, str]:
    definition = CATEGORY_DEFINITIONS[slug]
    return definition.get(locale, definition[DEFAULT_LOCALE])


def render_category_page(
    slug: str,
    apps: list[dict[str, Any]],
    overrides: dict[str, Any],
    locale: str = DEFAULT_LOCALE,
    locales: list[str] | None = None,
) -> str:
    definition = category_definition(slug, locale)
    strings = ui_strings(locale)
    page_locales = locales or [DEFAULT_LOCALE]
    alternates = hreflang_alternates(page_locales, lambda loc: category_url(slug, loc))
    lang_links = language_links(page_locales, locale, lambda loc: category_href(slug, loc))
    title = f"{definition['title']} | ZEC Apps"
    description = definition["description"]
    cards = "\n".join(render_app_mini_card(app, overrides, locale) for app in apps)
    body = f"""
  <main>
    <section class="hero">
      <div>
        <h1>{render_label(definition['title'])}</h1>
        <p class="tagline">{html.escape(description)}</p>
        <div class="actions">
          <a class="button" href="{html.escape(apps_index_href(locale), quote=True)}">{html.escape(str(strings['all_apps']))}</a>
        </div>
      </div>
    </section>

    <section class="section">
      <h2>{render_label(str(strings['apps_heading']))}</h2>
      <div class="app-grid">
{cards}
      </div>
    </section>
  </main>
"""
    return render_shell(
        title,
        description,
        category_url(slug, locale),
        body,
        "",
        locale,
        "",
        alternates,
        lang_links,
    )


# 一覧は各アプリを一度だけ掲載。複数選択できる分類ページとは独立させる。
JA_PURPOSES = [
    ("family", "家族・見守り・伝える", [
        "foot-size-check", "baby-teeth-log", "monitor-cam", "warekiyakudoshichecker",
        "big-text-note", "accesslens", "help-screen-sos",
    ]),
    ("study", "文字・音声・勉強", [
        "ocr-copy", "voicecopy-audio-to-text", "pinlog-text-notes", "clipmd",
        "cleanurl-tap", "study-buddy-timer", "hiraku-tategaki-bunko",
    ]),
    ("daily", "毎日の記録", [
        "foodsnapquest", "photo-day", "pooptap-daily-tracker", "pilltap", "baronote",
        "caffeinetap", "waterdone", "sheep-to-sleep", "donetoday-daily-log",
        "taplog-mood-tracker", "body-rhythm-log",
    ]),
    ("media", "写真・動画", [
        "slow-motion-speed-up-video", "undocam", "mute-video-before-share", "blur-before-share",
        "cute-privacy-stamp", "exifoff", "resize-photo-to-kb-jpg", "photo-stamp-cutout-stickers",
        "card-centering-camera",
    ]),
    ("life", "暮らし・予定・計算", [
        "laundrytap", "today-ready", "packed", "expiry-catch-coupon-tracker",
        "plant-tap-watering-reminder",
    ]),
    ("travel", "電車・旅行・会話", [
        "station-alarm-gps-stop-alert", "korean-travel-phrase-card",
        "japanese-phrase-cards",
    ]),
    ("play", "歌・遊び", ["utasen-vocal-pitch-monitor", "number-forge-daily-puzzle", "sillycombovoice"]),
]


def render_ja_directory(apps: list[dict[str, Any]], overrides: dict[str, Any]) -> str:
    remaining = {app["slug"]: app for app in apps}
    groups = []
    for key, title, slugs in JA_PURPOSES:
        group = [remaining.pop(slug) for slug in slugs if slug in remaining]
        if group:
            groups.append((key, title, group))
    if remaining:
        print("warning: 未分類のアプリ: " + ", ".join(remaining), file=sys.stderr)
        groups.append(("other", "その他", list(remaining.values())))
    links = []
    sections = []
    for key, title, group in groups:
        links.append(f'<a class="category-link" href="#{key}">{title}</a>')
        cards = "\n".join(render_app_mini_card(app, overrides, "ja") for app in group)
        sections.append(f"""    <section class="section">
      <h2 id="{key}" tabindex="-1">{title}</h2>
      <div class="app-grid">
{cards}
      </div>
    </section>""")
    return f"""
  <main>
    <h1>{render_label(ui_strings("ja")["apps_index_title"])}</h1>
    <nav class="category-links" aria-label="目的別">{"".join(links)}</nav>
{chr(10).join(sections)}
{render_guides_section("ja")}
  </main>
"""


def render_locale_apps_index(
    apps: list[dict[str, Any]],
    overrides: dict[str, Any],
    locale: str,
    locales: list[str],
) -> str:
    strings = ui_strings(locale)
    title = str(strings["apps_index_title"])
    description = str(strings["apps_index_description"])
    alternates = hreflang_alternates(locales, apps_index_url)
    lang_links = language_links(locales, locale, apps_index_href)
    if locale == "ja":
        body = render_ja_directory(apps, overrides)
    else:
        cards = "\n".join(render_app_mini_card(app, overrides, locale) for app in apps)
        body = f"""
  <main>
    <section class="hero">
      <div>
        <h1>{render_label(title)}</h1>
        <p class="tagline">{html.escape(description)}</p>
      </div>
    </section>

    <section class="section">
      <h2>{render_label(str(strings['apps_heading']))}</h2>
      <div class="app-grid">
{cards}
      </div>
    </section>
  </main>
"""
    return render_shell(
        f"{title} | ZEC Inc.",
        description,
        apps_index_url(locale),
        body,
        "",
        locale,
        "",
        alternates,
        lang_links,
    )


def remove_generated_dirs(valid_slugs: set[str], marker_name: str) -> None:
    if not APPS_DIR.exists():
        return
    for child in APPS_DIR.iterdir():
        if child.is_dir() and child.name not in valid_slugs and (child / marker_name).exists():
            for path in sorted(child.rglob("*"), reverse=True):
                if path.is_file():
                    path.unlink()
                elif path.is_dir():
                    path.rmdir()
            child.rmdir()


def remove_stale_locale_dirs(parent_dir: Path, expected_locales: set[str]) -> None:
    """Remove locale subdirectories of a generated page dir that are no longer produced."""
    if not parent_dir.exists():
        return
    for child in parent_dir.iterdir():
        if not child.is_dir() or child.name in expected_locales:
            continue
        if not (child / "index.html").exists():
            continue
        for path in sorted(child.rglob("*"), reverse=True):
            if path.is_file():
                path.unlink()
            elif path.is_dir():
                path.rmdir()
        child.rmdir()


def render_ja_redirect(app: dict[str, Any], overrides: dict[str, Any]) -> str:
    title = f"「{display_name(app, overrides, 'ja')}」の日本語ページへ移動します"
    href = html.escape(page_href(app, "ja"), quote=True)
    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
{render_head(title, title, page_url(app, "ja"))}  <meta name="robots" content="noindex">
  <meta http-equiv="refresh" content="0; url={href}">
  <link rel="stylesheet" href="/assets/site.css?v=20261229a">
</head>
<body>
  <main><p><a href="{href}">{html.escape(title)}</a></p></main>
</body>
</html>
"""


def write_detail_pages(apps: list[dict[str, Any]], overrides: dict[str, Any], ctx: BuildContext) -> list[str]:
    generated_urls: list[str] = []
    valid_slugs = {str(app["slug"]) for app in apps} | set(CATEGORY_DEFINITIONS)
    remove_generated_dirs(valid_slugs, DETAIL_MARKER)
    RELATED_BY_CATEGORY.clear()
    APP_CATEGORY_CACHE.clear()
    for app in apps:
        cats = app_categories(app, overrides, BuildContext())
        APP_CATEGORY_CACHE[str(app["slug"])] = cats
        for slug in cats:
            RELATED_BY_CATEGORY.setdefault(slug, []).append(app)
    for app in apps:
        app_dir = APPS_DIR / str(app["slug"])
        app_dir.mkdir(parents=True, exist_ok=True)
        (app_dir / DETAIL_MARKER).write_text("Generated by scripts/update_apps_page.py\n", encoding="utf-8")
        if app.get("jpOnly"):
            write_page(app_dir / "index.html", render_ja_redirect(app, overrides))
        else:
            write_page(app_dir / "index.html", render_detail_page(app, overrides, ctx))
            generated_urls.append(page_url(app))

        extra_locales = [locale for locale in app_locales(app, overrides) if locale != DEFAULT_LOCALE]
        remove_stale_locale_dirs(app_dir, set(extra_locales))
        for locale in extra_locales:
            locale_dir = app_dir / locale
            locale_dir.mkdir(parents=True, exist_ok=True)
            # Until Japanese copy is available, use the JP listing without English placeholder text.
            listing_only = app.get("jpOnly") and not has_manual_content(
                app_override_for(app, overrides).get("locales", {}).get("ja")
            )
            if locale in LIGHT_LOCALES or listing_only:
                page = render_light_detail_page(app, overrides, locale)
            else:
                page = render_detail_page(app, overrides, ctx, locale)
            write_page(locale_dir / "index.html", page)
            generated_urls.append(page_url(app, locale))
    return generated_urls


def write_category_pages(
    apps: list[dict[str, Any]], overrides: dict[str, Any], ctx: BuildContext, locales: list[str]
) -> list[str]:
    category_apps: dict[str, list[dict[str, Any]]] = {slug: [] for slug in CATEGORY_DEFINITIONS}
    for app in apps:
        for slug in app_categories(app, overrides, ctx):
            category_apps[slug].append(app)

    extra_locales = [locale for locale in locales if locale != DEFAULT_LOCALE]
    generated_urls: list[str] = []
    valid_slugs = {str(app["slug"]) for app in apps} | set(CATEGORY_DEFINITIONS)
    remove_generated_dirs(valid_slugs, CATEGORY_MARKER)
    for slug, apps_for_category in category_apps.items():
        if not apps_for_category:
            continue
        category_dir = APPS_DIR / slug
        category_dir.mkdir(parents=True, exist_ok=True)
        (category_dir / CATEGORY_MARKER).write_text("Generated by scripts/update_apps_page.py\n", encoding="utf-8")
        page_locales = [DEFAULT_LOCALE] + [
            locale for locale in extra_locales
            if locale not in MANUAL_LOCALES or (has_category_page(slug, locale) and any(
                locale in app_locales(app, overrides) for app in apps_for_category
            ))
        ]
        remove_stale_locale_dirs(category_dir, set(page_locales[1:]))
        for locale in page_locales:
            locale_apps = listing_apps(apps_for_category, overrides, locale)
            locale_dir = category_dir if locale == DEFAULT_LOCALE else category_dir / locale
            locale_dir.mkdir(parents=True, exist_ok=True)
            write_page(
                locale_dir / "index.html",
                render_category_page(slug, locale_apps, overrides, locale, page_locales),
            )
            generated_urls.append(category_url(slug, locale))
    return generated_urls


def light_index_locales(apps: list[dict[str, Any]]) -> list[str]:
    return [code for code in LIGHT_LOCALES if any(code in app.get("l10n", {}) for app in apps)]


def write_locale_indexes(apps: list[dict[str, Any]], overrides: dict[str, Any], locales: list[str]) -> list[str]:
    extra_locales = [
        locale for locale in locales if locale != DEFAULT_LOCALE
        and (locale not in MANUAL_LOCALES or any(locale in app_locales(app, overrides) for app in apps))
    ] + light_index_locales(apps)
    remove_generated_dirs(set(extra_locales), LOCALE_INDEX_MARKER)
    generated_urls: list[str] = []
    page_locales = [DEFAULT_LOCALE] + extra_locales
    for locale in extra_locales:
        locale_apps = listing_apps(apps, overrides, locale)
        locale_dir = APPS_DIR / locale
        locale_dir.mkdir(parents=True, exist_ok=True)
        (locale_dir / LOCALE_INDEX_MARKER).write_text("Generated by scripts/update_apps_page.py\n", encoding="utf-8")
        write_page(
            locale_dir / "index.html",
            render_locale_apps_index(locale_apps, overrides, locale, page_locales),
        )
        generated_urls.append(apps_index_url(locale))
    return generated_urls


def update_apps_index(apps: list[dict[str, Any]], overrides: dict[str, Any]) -> None:
    if not APPS_PAGE.exists():
        raise RuntimeError(f"Apps page not found: {APPS_PAGE}")
    html_text = APPS_PAGE.read_text(encoding="utf-8")
    marker_pattern = re.compile(rf"{re.escape(START_MARKER)}.*?{re.escape(END_MARKER)}", flags=re.DOTALL)
    if not marker_pattern.search(html_text):
        raise RuntimeError("Apps page markers were not found. Refusing to overwrite the page.")
    updated = marker_pattern.sub(render_cards(apps, overrides), html_text, count=1)
    # Keep the hand-written shell, updating only the new locale links we own.
    updated = re.sub(r'^.* data-app-manual-locale="[^"]+"[^\n]*\n', '', updated, flags=re.MULTILINE)
    manual_locales = [code for code in sorted(MANUAL_LOCALES) if any(code in app_locales(app, overrides) for app in apps)]
    alternate_links = ''.join(
        f'  <link rel="alternate" hreflang="{HTML_LANG.get(code, code)}" href="{apps_index_url(code)}" data-app-manual-locale="{code}">\n'
        for code in manual_locales
    )
    nav_links = ''.join(
        f'        <a href="{apps_index_href(code)}" lang="{HTML_LANG.get(code, code)}" hreflang="{HTML_LANG.get(code, code)}" data-app-manual-locale="{code}">{LANGUAGE_NAMES[code]}</a>\n'
        for code in manual_locales
    )
    updated = updated.replace('</head>', alternate_links + '</head>', 1)
    updated = updated.replace('      </nav>', nav_links + '      </nav>', 1)
    if updated != html_text:
        CHANGED_PAGES.add(APPS_PAGE)
        APPS_PAGE.write_text(updated, encoding="utf-8", newline="\n")


def render_guides_section(locale: str) -> str:
    if locale == "ja":
        title, description, href, label = ("使い方のガイド", "子どもの足の測り方、勉強のコツ、画像の文字をコピーする方法を紹介します。", "/guides/", "ガイド一覧を見る")
    else:
        title, description, href, label = ("Practical guides", "Explore ways to measure children's feet, build study habits, and copy text from images.", "/guides/en/", "Browse all guides")
    return f'''    <section class="section">
      <h2>{title}</h2>
      <p>{description}</p>
      <a class="button" href="{href}">{label}</a>
    </section>'''


def update_home_descriptions(text: str, count: int) -> str:
    # Templates live on the meta elements: never insert HTML comments into attributes.
    def replace(match: re.Match) -> str:
        tag = match.group(0)
        template = re.search(r'data-home-count-template="([^"]*)"', tag)
        description = html.escape(html.unescape(template[1]).replace("{count}", str(count)), quote=True)
        return re.sub(r'\bcontent="[^"]*"', lambda _: f'content="{description}"', tag)
    return re.sub(r'<meta\b[^>]*data-home-count-template="[^"]*"[^>]*>', replace, text)


def update_home_featured(apps: list[dict[str, Any]], ctx: "BuildContext") -> None:
    """Fill the top pages' featured-app cards and app count from the App Store lookup."""
    if not HOME_FEATURED_JSON.exists():
        return
    entries = json.loads(HOME_FEATURED_JSON.read_text(encoding="utf-8"))
    by_bundle = {str(app.get("bundleId", "")).strip(): app for app in apps}
    for page, locale in ((HOME_PAGE, "ja"), (HOME_PAGE_EN, DEFAULT_LOCALE)):
        if not page.exists():
            continue
        html_text = page.read_text(encoding="utf-8")
        if HOME_FEATURED_START not in html_text:
            continue
        items = []
        for entry in entries:
            app = by_bundle.get(entry["bundleId"])
            if app and app.get("jpOnly"):
                continue
            if not app:
                if locale == "ja":
                    ctx.warnings.append(f"home featured app not on the App Store: {entry['bundleId']}")
                continue
            text = entry if locale == "ja" else entry.get(locale)
            if not isinstance(text, dict):
                ctx.warnings.append(f"home featured app has no {locale} text: {entry['bundleId']}")
                continue
            items.append({"name": text["name"], "q": text["q"], "d": text["d"],
                          "icon": list_icon_url(app), "url": app_store_url(app, locale),
                          "detail_url": page_href(app, locale)})
        cards = []
        for it in items:
            e = {k: html.escape(v, quote=True) for k, v in it.items()}
            cards.append(
                f'      <article class="work">'
                f'<img alt="" src="{e["icon"]}" width="64" height="64" loading="lazy">'
                f'<q>{e["q"]}</q><b>{render_label(it["name"])}</b><p>{e["d"]}</p>'
                f'<div class="work-actions"><a href="{e["detail_url"]}">{"詳しく見る" if locale == "ja" else "Learn more"}</a>'
                f'<a href="{e["url"]}" target="_blank" rel="noopener">App Store ↗</a></div></article>'
            )
        data = json.dumps(items, ensure_ascii=False).replace("</", "<\\/")
        block = "\n".join([HOME_FEATURED_START, '    <div class="works">', *cards, "    </div>",
                             f'    <script type="application/json" id="featured-data">{data}</script>',
                             f"    {HOME_FEATURED_END}"])
        updated = re.sub(rf"{re.escape(HOME_FEATURED_START)}.*?{re.escape(HOME_FEATURED_END)}", lambda _: block, html_text, count=1, flags=re.DOTALL)
        count = sum(locale == "ja" or not app.get("jpOnly") for app in apps)
        updated = re.sub(rf"{re.escape(HOME_COUNT_START)}.*?{re.escape(HOME_COUNT_END)}",
                         lambda _: f"{HOME_COUNT_START}{count}{HOME_COUNT_END}", updated, flags=re.DOTALL)
        updated = update_home_descriptions(updated, count)
        if updated != html_text:
            CHANGED_PAGES.add(page)
            page.write_text(updated, encoding="utf-8", newline="\n")


def write_sitemap(urls: list[str]) -> None:
    unique_urls = []
    seen: set[str] = set()
    for url in [SITE_ORIGIN + "/", SITE_ORIGIN + "/en/", SITE_ORIGIN + "/apps/", SITE_ORIGIN + "/works/"] + urls:
        if url not in seen:
            seen.add(url)
            unique_urls.append(url)
    today = datetime.now(timezone.utc).date().isoformat()
    previous: dict[str, str] = {}
    if SITEMAP_XML.exists():
        previous = dict(
            re.findall(
                r"<loc>([^<]+)</loc>\s*<lastmod>([^<]+)</lastmod>",
                SITEMAP_XML.read_text(encoding="utf-8"),
            )
        )

    def lastmod_for(url: str) -> str:
        # Keep the previous date unless this run actually rewrote the page, so the
        # weekly run does not stamp every URL as modified.
        relative = url[len(SITE_ORIGIN):].strip("/")
        page = ROOT_DIR / relative / "index.html" if relative else ROOT_DIR / "index.html"
        old = previous.get(html.escape(url)) or previous.get(url)
        # Hand-edited guides bypass write_page. Use the article's revision date.
        if relative.startswith("guides/") and page.is_file():
            modified = re.search(r'"dateModified"\s*:\s*"(\d{4}-\d{2}-\d{2})"', page.read_text(encoding="utf-8"))
            if modified:
                return max(old or "", modified.group(1))
        if old and page not in CHANGED_PAGES:
            return old
        return today

    entries = "\n".join(
        f"  <url>\n    <loc>{html.escape(url)}</loc>\n    <lastmod>{lastmod_for(url)}</lastmod>\n  </url>"
        for url in unique_urls
    )
    SITEMAP_XML.write_text(
        f"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
{entries}
</urlset>
""",
        encoding="utf-8",
        newline="\n",
    )


def write_robots() -> None:
    ROBOTS_TXT.write_text(
        f"""User-agent: *
Allow: /
Allow: /apps/

Sitemap: {SITE_ORIGIN}/sitemap.xml
""",
        encoding="utf-8",
        newline="\n",
    )


def write_llms(apps: list[dict[str, Any]], overrides: dict[str, Any]) -> None:
    lines = [
        "# ZEC Apps",
        "",
        "ZEC Apps are small iPhone apps from ZEC Inc. for everyday records, quick checks, travel, family routines, widgets, and focused utilities.",
        "",
        "Canonical app index: https://zec-inc.jp/apps/",
        "",
        "## Apps",
    ]
    for app in listing_apps(apps, overrides, DEFAULT_LOCALE):
        summary = short_description(app, overrides)
        why = override_list(app_override_for(app, overrides).get("why"), [])
        if why:
            first_sentence = re.split(r"(?<=[.!?。！？])\s*", clean_text(why[0]), maxsplit=1)[0]
            summary += " " + truncate_text(first_sentence, 110)
        lines.append(f"- {app_name(app)}: {summary} https://zec-inc.jp/apps/{app['slug']}/")
    lines.extend(
        [
            "",
            "## Category Pages",
        ]
    )
    for slug in CATEGORY_DEFINITIONS:
        definition = category_definition(slug, DEFAULT_LOCALE)
        lines.append(f"- {definition['title']}: https://zec-inc.jp/apps/{slug}/")
    lines.extend(["", "## Localized App Indexes"])
    manual_locales = [code for code in sorted(MANUAL_LOCALES) if any(code in app_locales(app, overrides) for app in apps)]
    for locale in ["ja"] + manual_locales + light_index_locales(apps):
        lines.append(f"- {LANGUAGE_NAMES[locale]}: {apps_index_url(locale)}")
    for locale in manual_locales:
        lines.extend(["", f"## {LANGUAGE_NAMES[locale]}"])
        for app in listing_apps(apps, overrides, locale):
            copy = localized_override(app, overrides, locale)
            title = copy.get("page_title") or display_name(app, overrides, locale)
            lines.append(f"- {title}: {page_url(app, locale)}")
    guides = {}
    for app in apps:
        for locale in app_locales(app, overrides):
            for guide in app_guides(app, overrides, locale):
                if guide["url"].startswith("/guides/"):
                    guides[guide["url"]] = guide["title"]
    if guides:
        lines.extend(["", "## Guides"])
        for path, title in sorted(guides.items()):
            lines.append(f"- {title}: {SITE_ORIGIN}{path}")
    lines.extend(
        [
            "",
            "Use the pages above as the canonical first-party source for ZEC app purpose, intended users, privacy notes, FAQs, and App Store links.",
        ]
    )
    LLMS_TXT.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def write_manifest(apps: list[dict[str, Any]], category_urls: list[str]) -> None:
    detail_slugs = sorted(str(app["slug"]) for app in apps)
    jp_only_slugs = sorted(str(app["slug"]) for app in apps if app.get("jpOnly"))
    category_slugs = sorted(
        {
            slug
            for slug in (url.rstrip("/").rsplit("/", 1)[-1] for url in category_urls)
            if slug in CATEGORY_DEFINITIONS
        }
    )
    APPS_MANIFEST.write_text(
        json.dumps(
            {"detail_slugs": detail_slugs, "category_slugs": category_slugs, "jp_only_slugs": jp_only_slugs},
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


def run_build(strict: bool = False, *, offline: bool = False) -> tuple[list[dict[str, Any]], list[str]]:
    CHANGED_PAGES.clear()
    ctx = BuildContext(strict=strict)
    overrides = load_overrides(ctx)
    apps = assign_slugs(fetch_apps(offline=offline), overrides, ctx)
    locales = [DEFAULT_LOCALE] + site_locales(overrides)
    if "ja" not in locales and any(app.get("jpOnly") for app in apps):
        locales.append("ja")
    update_apps_index(apps, overrides)
    update_home_featured(apps, ctx)
    detail_urls = write_detail_pages(apps, overrides, ctx)
    locale_index_urls = write_locale_indexes(apps, overrides, locales)
    category_urls = write_category_pages(apps, overrides, ctx, locales)
    write_manifest(apps, category_urls)
    guide_urls = sorted(
        SITE_ORIGIN + "/" + str(page.parent.relative_to(ROOT_DIR)).replace("\\", "/") + "/"
        for page in (ROOT_DIR / "guides").glob("**/index.html")
    ) if (ROOT_DIR / "guides").exists() else []
    write_sitemap(detail_urls + locale_index_urls + category_urls + guide_urls)
    write_robots()
    write_llms(apps, overrides)

    for warning in ctx.warnings:
        print(f"warning: {warning}", file=sys.stderr)
    if strict and ctx.warnings:
        raise RuntimeError(f"Strict mode failed with {len(ctx.warnings)} warning(s).")
    return apps, detail_urls + category_urls


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--strict", action="store_true", help="Treat warnings as build failures.")
    parser.add_argument("--offline", action="store_true", help="CI only: use all committed storefront caches without network access.")
    args = parser.parse_args(argv)
    try:
        run_build(strict=args.strict, offline=args.offline)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
