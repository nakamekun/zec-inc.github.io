# ZEC Inc. Website

This repository contains the source for the ZEC Inc. company website.
The site is published as a static site on GitHub Pages.

Design rules (colors, type, spacing, components, don'ts): [`DESIGN.md`](DESIGN.md)

## Pages

- Home page: `index.html`
- Apps page: `/apps/`
- Apps page source: `apps/index.html`

## Apps Sync

- Sync script: `scripts/update_apps_page.py`
- Purpose:
  Fetch the public ZEC Inc. app list from the App Store and reflect it into `/apps/`.
- Data source:
  Apple Lookup API
- Developer ID:
  `1889726396`

The apps page is generated locally and committed as static HTML.
The live website does not call the App Store API at page-view time.

The weekly GitHub Actions workflow `.github/workflows/update-apps-page.yml`
runs the same generator, commits generated changes only when files changed, and
opens a single failure issue if the scheduled update fails.

### API endpoint

`https://itunes.apple.com/lookup?id=1889726396&entity=software&country=us&limit=200`

### How it works

- The script fetches App Store app data for ZEC Inc.
- Only `kind == software` entries are used.
- The script also checks `artistId == 1889726396`.
- `apps/index.html` contains these markers:
  - `<!-- APPS_LIST_START -->`
  - `<!-- APPS_LIST_END -->`
- Only the HTML inside that marker range is replaced.
- The page layout, header, lead text, and footer stay manual.

## Run

Windows:

```powershell
python scripts\update_apps_page.py
```

macOS / Linux:

```bash
python3 scripts/update_apps_page.py
```

Normal runs fetch all storefronts online. A failed lookup stops before any page
generation; it never silently substitutes an old cache. After changing the
generator, run this online command and `python3 scripts/validate_apps_pages.py`.
Keep all five `data/app-store-lookup-cache*.json` snapshots with the resulting
pages, including the home pages, so Chinese and Korean pages remain reproducible.

Push/PR CI uses `python3 scripts/update_apps_page.py --strict --offline` to read
those committed snapshots without contacting Apple. Missing or invalid caches
fail the build. It checks the complete diff (including sitemap dates) and new
untracked files; it does not hide generated content differences. Use offline
mode for CI/reproducibility checks, not to refresh production pages from old data.
Existing sitemap dates stay unchanged when page content is unchanged.

Home description meta elements use `data-home-count-template` with `{count}`;
the generator fills both descriptions and the visible `HOME_COUNT` from the same
app list. `page_title` in an app override or locale can add App Store subtitle
words to the title without changing its display name.
Titles are locale-specific; an English `page_title` is not inherited by translated pages.
App list and category detail links include the app name and its short description.
App Store genres are mapped to supported `applicationCategory` values; unknown genres
omit this optional field. App JSON-LD does not include an Organization publisher.

`guides` (an array of `{"url", "title"}`) lists the app's guide articles in a
"Guides" section directly below the FAQ; the first guide also gets a button in the
detail hero. Set it in the app's English override or the corresponding locale
block (`locales.ja`, and `locales.ko` / `locales.zh-hant` for the light pages);
pages without a guide in their own language do not show the section, and English
guides are never inherited by translated pages. The legacy `guide_url` /
`guide_title` pair is still read as the first guide. `validate_apps_pages.py`
checks that every declared guide is linked from the generated page.

Guide indexes are `/guides/` (Japanese) and `/guides/en/` (English). Existing
articles retain `/guides/<topic>/` and `/guides/<topic>/ja/`. Both indexes and
articles are included in the sitemap by the guide-directory scan.

## Mobile line breaks

For a long Japanese or Chinese label, add the exact visible text to
`data/wrap-phrases.txt`. Put `¦` at approved break points and keep the original
spaces, as in `暗記・勉強タイマー¦ Study Buddy`. The generator uses those breaks
only in visible HTML. Keep the source text in the overrides free of markup.
For hand-written guides, use the same inline `span.phrase` markup in the page.
Register new multiword names and measurements in `scripts/text_wrap.py`.

Run `python3 scripts/update_apps_page.py --strict --offline` for a layout-only
rebuild. The normal validator checks all HTML at 320, 375, 390 and 430 CSS
pixels. Run `python3 scripts/validate_apps_pages.py --all-widths` to include
360, 402 and 440. The offline check estimates line breaks with fallback font
advances and mobile box sizes, with and without balanced wrapping. Keep
`scripts/validate_wrap.py` in sync with changes to those sizes. Confirm the
web fonts and text zoom on a phone.

## Localization

English is the canonical language. Japanese pages are generated from
`locales.ja` blocks in `data/app-details-overrides.json`:

- App detail pages: `/apps/<slug>/ja/`
- Apps index: `/apps/ja/`
- Category pages: `/apps/<category>/ja/`

The generator localizes section headings and navigation (`UI_STRINGS` in
`scripts/update_apps_page.py`), emits `hreflang` alternate links on every
page pair (`en` / `ja` / `x-default` → en), switches App Store links to the
`apps.apple.com/jp/` storefront on ja pages, and includes all ja URLs in
`sitemap.xml`. Base Japanese copy on each app's fastlane ja metadata and docs.

The same editorial format covers Brazilian Portuguese (`pt-br`), Polish (`pl`),
Italian (`it`), Spanish (`es`), German (`de`) and French (`fr`). Use the lowercase
code in `locales.<code>` and `/apps/<slug>/<code>/`. For Brazil the HTML language
is `pt-BR` and the storefront is `br`. Spanish uses one page and the Spain store.
The generator reads countries and currencies from `MANUAL_STORES`, navigation
labels from `LANGUAGE_NAMES`, and controls from `UI_STRINGS`. The two detail
buttons include `ct=a-<store_campaign>-<code>`.

Put up to five numbered iPhone store images in
`assets/apps/<slug>/screenshots/<code>/`. Refresh these files when the store
artwork changes. An empty directory falls back to the default gallery.
Images or URL metadata alone do not create a page. The localized directory,
`llms.txt` and `sitemap.xml` include the available translations. Category links
require a translated entry in `CATEGORY_DEFINITIONS` and a curated selection
in `has_category_page`. The zh-hans, zh-hant and ko pages use `LIGHT_LOCALES`.

Optional detail fields can be added at the app's top level (English) or inside
any hand-written locale block:

- `why`: an array of paragraphs explaining the problem and why the app is
  useful. Put the direct answer in the first sentence. When supplied, this
  section takes the overview's position after screenshots and before features.
  Apps without `why` retain their existing overview.
- `comparison`: an object with string `intro`, `checked_on` (`YYYY-MM-DD`),
  and `summary` fields, plus a `rows` array. Each row has string `option`,
  `good_at`, and `trade_off` fields, and `kind` set to `built-in`, `app`,
  `web`, or `manual`. It appears after usage as a table, with one card per
  option on narrow screens and a localized date below it.
- `best_for` and `not_for`: arrays of strings describing suitable users and
  unsuitable use cases with alternative methods. They appear after the
  comparison and before pricing.

These fields are optional and are not inherited from English into localized
pages. When absent, the existing detail HTML stays unchanged. The generator
reports invalid types and invalid comparison dates through its warnings;
`--strict` treats those warnings as failures. `llms.txt` appends the first
sentence of English `why` after the existing summary, using the same
110-character truncation rule for the added sentence.

Examples live only in `tests/fixtures/app-details-why-compare.json`; production
copy in `data/app-details-overrides.json` is maintained separately. Run the
offline fixture tests with `python3 -m unittest discover -s tests -v`.

## Sitemap and llms.txt

- `sitemap.xml` keeps the previous `lastmod` of a URL unless this run actually
  rewrote that page, so weekly runs only touch URLs whose content changed.
- `llms.txt` lists every app in the Lookup result (not a hand-picked subset).

## After Updating

1. Run `git diff`
2. Confirm each app link in `apps/index.html` points to an individual App Store `trackViewUrl`
3. Confirm `Coming soon` is not present
4. Open `apps/index.html` locally and verify the layout

## Commit / Push Flow

```powershell
python scripts\update_apps_page.py
git diff
git add apps/index.html scripts/update_apps_page.py README.md
git commit -m "Update apps page"
git push
```

## Notes

- Use the Apple Lookup API, not App Store HTML scraping.
- Do not add runtime API calls to the published page.
- Do not change content outside the marker range unless you are intentionally editing the page design.
- Keep design-only changes and app-list sync changes in separate commits when possible.
- Re-run the script after releasing a new app on the App Store.
