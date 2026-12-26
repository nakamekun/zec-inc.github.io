#!/usr/bin/env python3
"""Validate generated ZEC Apps static pages."""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.parse
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

from validate_wrap import WIDTHS, validate_mobile

ROOT_DIR = Path(__file__).resolve().parent.parent
SITE_ORIGIN = "https://zec-inc.jp"
APPS_DIR = ROOT_DIR / "apps"
SITEMAP_XML = ROOT_DIR / "sitemap.xml"
APPS_MANIFEST = ROOT_DIR / "data" / "apps-manifest.json"
DETAIL_OVERRIDES = ROOT_DIR / "data" / "app-details-overrides.json"
DETAIL_MARKER = ".generated-app-detail"
CATEGORY_MARKER = ".generated-app-category"
LOCALE_INDEX_MARKER = ".generated-app-locale-index"


class PageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: list[str] = []
        self.json_ld_blocks: list[str] = []
        self._in_json_ld = False
        self._json_buffer: list[str] = []
        self.title_seen = False
        self.meta_description_seen = False
        self.canonical = ""
        self.noindex = False
        self.refresh = ""
        self.hreflang_seen = False
        self.og_title_seen = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_dict = {name: value or "" for name, value in attrs}
        if tag == "a" and attrs_dict.get("href"):
            self.links.append(attrs_dict["href"])
        if tag == "title":
            self.title_seen = True
        if tag == "meta" and attrs_dict.get("name") == "description" and attrs_dict.get("content"):
            self.meta_description_seen = True
        if tag == "link" and attrs_dict.get("rel") == "canonical" and attrs_dict.get("href"):
            self.canonical = attrs_dict["href"]
        if tag == "link" and attrs_dict.get("hreflang"):
            self.hreflang_seen = True
        if tag == "meta" and attrs_dict.get("name") == "robots":
            self.noindex = "noindex" in re.split(r"[,\s]+", attrs_dict.get("content", "").lower())
        if tag == "meta" and attrs_dict.get("http-equiv", "").lower() == "refresh":
            self.refresh = attrs_dict.get("content", "")
        if tag == "meta" and attrs_dict.get("property") == "og:title" and attrs_dict.get("content"):
            self.og_title_seen = True
        if tag == "script" and attrs_dict.get("type") == "application/ld+json":
            self._in_json_ld = True
            self._json_buffer = []

    def handle_data(self, data: str) -> None:
        if self._in_json_ld:
            self._json_buffer.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "script" and self._in_json_ld:
            self._in_json_ld = False
            self.json_ld_blocks.append("".join(self._json_buffer).strip())


def page_path_for_url(url: str, source_path: Path) -> Path | None:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme and parsed.netloc and parsed.netloc != "zec-inc.jp":
        return None
    if parsed.scheme in {"mailto", "tel", "itms-apps"}:
        return None
    path = parsed.path or "/"
    if not parsed.scheme and not parsed.netloc and not url.startswith("/"):
        base_dir = source_path.parent
        if path.endswith("/"):
            return base_dir / path / "index.html"
        return base_dir / path
    if path == "/":
        return ROOT_DIR / "index.html"
    if path.endswith("/"):
        return ROOT_DIR / path.lstrip("/") / "index.html"
    return ROOT_DIR / path.lstrip("/")


def collect_pages() -> tuple[list[Path], list[Path], list[Path]]:
    detail_pages = sorted(path.parent / "index.html" for path in APPS_DIR.glob(f"*/{DETAIL_MARKER}"))
    category_pages = sorted(path.parent / "index.html" for path in APPS_DIR.glob(f"*/{CATEGORY_MARKER}"))
    locale_pages = sorted(path.parent / "index.html" for path in APPS_DIR.glob(f"*/{LOCALE_INDEX_MARKER}"))
    for marker in (DETAIL_MARKER, CATEGORY_MARKER):
        for marker_path in APPS_DIR.glob(f"*/{marker}"):
            locale_pages.extend(sorted(marker_path.parent.glob("*/index.html")))
    return detail_pages, category_pages, locale_pages


def parse_page(path: Path) -> PageParser:
    parser = PageParser()
    parser.feed(path.read_text(encoding="utf-8"))
    return parser


def validate_json_ld(path: Path, parser: PageParser, errors: list[str]) -> None:
    for block in parser.json_ld_blocks:
        try:
            json.loads(block)
        except json.JSONDecodeError as exc:
            errors.append(f"{path}: invalid JSON-LD: {exc}")


def validate_links(path: Path, parser: PageParser, errors: list[str]) -> None:
    for href in parser.links:
        if href.startswith("#"):
            continue
        target = page_path_for_url(href, path)
        if target is None:
            continue
        if not target.exists():
            errors.append(f"{path}: broken internal link {href} -> {target.relative_to(ROOT_DIR)}")


def validate_page_head(path: Path, parser: PageParser, errors: list[str]) -> None:
    if not parser.title_seen:
        errors.append(f"{path}: missing title")
    if not parser.meta_description_seen:
        errors.append(f"{path}: missing meta description")
    if not parser.canonical:
        errors.append(f"{path}: missing canonical")
    if path not in {ROOT_DIR / "privacy.html", ROOT_DIR / "support.html"} and not parser.og_title_seen:
        errors.append(f"{path}: missing og:title")


def validate_sitemap(expected_urls: set[str], errors: list[str], redirects: set[str] | None = None) -> None:
    if not SITEMAP_XML.exists():
        errors.append("missing sitemap.xml")
        return
    try:
        root = ET.parse(SITEMAP_XML).getroot()
    except ET.ParseError as exc:
        errors.append(f"invalid sitemap.xml: {exc}")
        return
    namespace = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    locs = {loc.text.strip() for loc in root.findall(".//sm:loc", namespace) if loc.text}
    missing = sorted(expected_urls - locs)
    for url in missing:
        errors.append(f"sitemap.xml missing {url}")
    for url in sorted(locs & (redirects or set())):
        errors.append(f"sitemap.xml includes redirect {url}")


def override_guides(value: dict) -> list[dict]:
    """Guides declared in one override block: `guides` [{url,title}] plus the legacy guide_url/guide_title pair."""
    guides = []
    if isinstance(value.get("guide_url"), str) and isinstance(value.get("guide_title"), str):
        guides.append({"url": value["guide_url"], "title": value["guide_title"]})
    guides.extend(item for item in (value.get("guides") or []) if isinstance(item, dict) and isinstance(item.get("url"), str))
    return guides


def validate_guide_sections(errors: list[str], redirects: set[Path]) -> None:
    """Every guide in the overrides must be linked from the app page of that language, inside the guide section."""
    if not DETAIL_OVERRIDES.exists():
        return
    try:
        overrides = json.loads(DETAIL_OVERRIDES.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        errors.append(f"invalid app detail overrides: {exc}")
        return
    for value in overrides.values():
        if not isinstance(value, dict) or not isinstance(value.get("slug"), str):
            continue
        blocks = {"en": value, **{code: loc for code, loc in (value.get("locales") or {}).items() if isinstance(loc, dict)}}
        for locale, block in blocks.items():
            guides = override_guides(block)
            if not guides:
                continue
            page = APPS_DIR / value["slug"] / ("index.html" if locale == "en" else f"{locale}/index.html")
            if page in redirects or not page.exists():
                continue  # ko/zh pages exist only when the App Store listing is in that language
            text = page.read_text(encoding="utf-8")
            match = re.search(r'<section class="block app-guide".*?</section>', text, re.DOTALL)
            if not match:
                errors.append(f"{page}: missing guide section for {len(guides)} guide(s)")
                continue
            for guide in guides:
                if f'href="{guide["url"]}"' not in match.group(0):
                    errors.append(f"{page}: guide section does not link {guide['url']}")
                target = page_path_for_url(guide["url"], page)
                if target is not None and not target.exists():
                    errors.append(f"{page}: guide {guide['url']} has no page")


def load_manifest(errors: list[str]) -> tuple[set[str], set[str], set[str]] | None:
    if not APPS_MANIFEST.exists():
        errors.append(f"missing {APPS_MANIFEST.relative_to(ROOT_DIR)} (run scripts/update_apps_page.py first)")
        return None
    try:
        manifest = json.loads(APPS_MANIFEST.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        errors.append(f"invalid apps manifest: {exc}")
        return None
    return (
        set(manifest.get("detail_slugs", [])),
        set(manifest.get("category_slugs", [])),
        set(manifest.get("jp_only_slugs", [])),
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--all-widths", action="store_true", help="also check 360, 402 and 440 CSS pixels")
    args = parser.parse_args(argv)

    errors: list[str] = []
    detail_pages, category_pages, locale_pages = collect_pages()
    manifest = load_manifest(errors)
    redirects: dict[Path, str] = {}
    ja_details: dict[Path, str] = {}
    if manifest is not None:
        expected_detail_slugs, expected_category_slugs, jp_only_slugs = manifest
        for slug in jp_only_slugs:
            app_dir = APPS_DIR / slug
            target = f"/apps/{slug}/ja/"
            redirects[app_dir / "index.html"] = target
            ja_details[app_dir / "ja/index.html"] = SITE_ORIGIN + target
            if slug not in expected_detail_slugs or set(app_dir.glob("*/index.html")) != {app_dir / "ja/index.html"}:
                errors.append(f"apps/{slug}/ must have exactly one detail page in Japanese")

        detail_slugs = {path.parent.name for path in detail_pages}
        for slug in sorted(expected_detail_slugs - detail_slugs):
            errors.append(f"missing detail page apps/{slug}/index.html")
        for slug in sorted(detail_slugs - expected_detail_slugs):
            errors.append(f"unexpected detail page apps/{slug}/index.html (not in apps manifest)")

        category_slugs = {path.parent.name for path in category_pages}
        for slug in sorted(expected_category_slugs - category_slugs):
            errors.append(f"missing category page apps/{slug}/index.html")
        for slug in sorted(category_slugs - expected_category_slugs):
            errors.append(f"unexpected category page apps/{slug}/index.html (not in apps manifest)")

    guide_pages = sorted((ROOT_DIR / "guides").glob("**/index.html"))
    pages = [ROOT_DIR / "index.html", ROOT_DIR / "en" / "index.html", APPS_DIR / "index.html", ROOT_DIR / "privacy.html", ROOT_DIR / "support.html"] + detail_pages + category_pages + locale_pages + guide_pages
    expected_sitemap_urls = {SITE_ORIGIN + "/", SITE_ORIGIN + "/en/", SITE_ORIGIN + "/apps/"}
    for path in detail_pages + category_pages + locale_pages + guide_pages:
        if path in redirects:
            continue
        rel = path.parent.relative_to(ROOT_DIR).as_posix()
        expected_sitemap_urls.add(f"{SITE_ORIGIN}/{rel}/")

    for path in pages:
        if not path.exists():
            errors.append(f"missing page {path.relative_to(ROOT_DIR)}")
            continue
        parsed = parse_page(path)
        if path in redirects:
            target = redirects[path]
            if not parsed.noindex or parsed.canonical != SITE_ORIGIN + target or parsed.hreflang_seen:
                errors.append(f"{path}: invalid redirect metadata")
            if parsed.refresh != f"0; url={target}" or target not in parsed.links:
                errors.append(f"{path}: missing redirect or link to {target}")
        elif path in ja_details:
            if parsed.hreflang_seen or parsed.noindex or parsed.canonical != ja_details[path]:
                errors.append(f"{path}: invalid Japanese detail metadata")
        validate_page_head(path, parsed, errors)
        validate_json_ld(path, parsed, errors)
        validate_links(path, parsed, errors)

    validate_sitemap(expected_sitemap_urls, errors, {f"{SITE_ORIGIN}/apps/{path.parent.name}/" for path in redirects})
    validate_guide_sections(errors, set(redirects))
    widths = (320, 360, 375, 390, 402, 430, 440) if args.all_widths else WIDTHS
    validate_mobile(ROOT_DIR, errors, widths)

    if errors:
        for error in errors:
            print(f"error: {error}", file=sys.stderr)
        return 1

    print(
        f"validated {len(detail_pages)} detail pages, {len(category_pages)} category pages, "
        f"{len(locale_pages)} locale pages, {len(guide_pages)} guide pages, and home/privacy/support pages; checked mobile wrapping on all HTML pages"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
