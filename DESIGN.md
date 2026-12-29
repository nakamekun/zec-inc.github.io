# DESIGN.md — zec-inc.jp の見た目の決まり

合同会社ゼクの会社HP(GitHub Pages, 静的サイト)の、実装済みの見た目の決まりを1枚にまとめたもの。
値はすべて `assets/site.css`・`index.html`/`en/index.html` の inline CSS・`scripts/update_apps_page.py` の実値から書いている。
読みやすさの根拠メモ: zec-dev 側 `apps/docs/strategy/hp-reading-layout-2026-12.md`。
アクセシビリティ点検の結果: [docs/a11y-audit-2026-12.md](docs/a11y-audit-2026-12.md)。

最終更新: 2026-12-29

## 1. 色(トークン)

CSS 変数で持つ。`assets/site.css` と `index.html`(トップ)で名前が違うが値は同じ。

| 役割 | site.css | index.html | 明るい表示(既定) | 暗い表示 |
|---|---|---|---|---|
| ページ背景 | `--bg` | `--paper` | `#F3F5F0` | `#12151B` |
| カード面 | `--surface` | `--card` | `#FFFFFF` | `#1B1F28` |
| 控えめな面(スクショ枠・表ヘッダ) | `--soft` | — | `#F7F8F4` | `#161A22` |
| 本文 | `--text` | `--ink` | `#1A1F2B` | `#ECEEF2` |
| 補助文字 | `--muted` | `--muted` | `#5A6270` | `#A3AAB6` |
| 線・枠 | `--line` | `--line` | `#D8DCD2` | `#2C323D` |
| アクセント(リンク・主ボタン・印) | `--accent` | `--tap` | `#2B59FF` | `#7C97FF` |
| 薄いアクセント(チップ・マーカー線・CTA 面) | `--accent-soft` | `--tap-soft` | `#E3E9FF` | `#232C48` |
| アクセント上の文字 | `--on-accent` | `--on-tap` | `#FFFFFF` | `#0E1220` |
| 予備の暖色(現在は未使用) | — | `--warm` | `#FF9A3C` | `#FFB26B` |

- 本文/背景 15.0:1、補助/背景 5.6:1、アクセント/背景 4.8:1、アクセント上の白 5.3:1(明るい表示)。暗い表示も全組み合わせ 4.5:1 以上。計算値は a11y 監査に記載。
- ロゴの点(`.logo i`)だけ `box-shadow:0 0 0 5px var(--accent-soft)`。それ以外に影は使わない。カードは 1px の `--line` で区切る。
- hover はアクセント色の枠(`border-color:var(--accent)`)と 2〜3px の浮き上がり(`translateY(-2px)`/`-3px`)。

## 2. 書体

| 用途 | 変数 | 書体 | 太さ |
|---|---|---|---|
| 見出し・ロゴ | `--display` | Zen Maru Gothic → Hiragino Maru Gothic ProN → Hiragino Sans | 900(ロゴ・h1・h2)、700(トップの吹き出し) |
| 本文 | `--body` | Zen Kaku Gothic New → -apple-system → Hiragino Sans → Noto Sans JP | 500(本文)、700(強調・ボタン・カード見出し) |
| 等幅(見出し上の小さなラベル・番号) | `--mono` | DM Mono → ui-monospace → Menlo | 400/500 |

Google Fonts から `display=swap` で読む。**書体の変更は未承認**(2026-12-04 時点)。本文の `letter-spacing:.02em`、`font-weight:500`。

## 3. 文字の大きさ・行間・幅(タイポ)

| 要素 | SP(〜899px) | PC(900px〜) | 行間 |
|---|---|---|---|
| 本文(`body`) | 16px | 17px | 1.8 |
| ガイド記事本文(`main.guide`) | 16px(冒頭段落 1.06em) | 18px(冒頭 19.08px) | 1.8(冒頭 1.85) |
| アプリ詳細の本文(`.prose p`) | 16px | 17px | 1.95 |
| 導入文(`.lead`, `.tagline`) | 16px | 17px | 1.8 |
| カード説明(`.app-card p` 等) | 14px | 15px | 1.6 |
| ヘッダー/フッターのナビ | 14px / 13px | 15px / 14px | 1.8 |
| 等幅ラベル(`.eyebrow`) | 12px | 13px | — |

- 1行の長さ: ガイド記事は `main.guide{max-width:41em}`(約40字)。アプリ詳細の本文は `.prose{max-width:42em}`。導入文は `max-width:40em`。
- 見出し: `h1` = display 900, `clamp(28px,4vw,42px)`(トップは `clamp(30px,4.4vw,50px)`)、行間 1.3、`text-wrap:balance`。`h2` = 22px(PC 24px)、トップは `clamp(26px,3.6vw,36px)`。アプリ詳細の `.block>h2` は左に 6×22px のアクセント棒(`::before`)。
- ガイド記事の見出し余白: `h2` 23px(SP 22 / PC 28)で `margin:56px 0 18px`(SP は上 44px)。`h3` 19px(SP 18 / PC 20)で `margin:36px 0 12px`(SP は上 30px)。`h2` 直後の `h3` は上 8px。上の余白は下の 1.5 倍以上にする。
- 段落間: 共通 `p{margin:0 0 1em}`、アプリ詳細 `.prose p` 1.2em、ガイド記事 `main.guide p` 1.5em。
- 強調: `main.guide strong` は太字 + マーカー線(`linear-gradient(transparent 58%, var(--accent-soft) 58%)`, `box-decoration-break:clone`)。
- 注記の囲み(`main.guide p.note`): カード面 + 1px 線 + 左 4px のアクセント線、角丸 12px、`padding:14px 18px`、文字 .95em。注記の中の `strong` はマーカーなしでアクセント色。出典の後の注記(`ul.sources+p.note`)は補助色・左線も `--line`。
- リンク: 色(アクセント)+ 下線。共通 `text-decoration-thickness:1px; text-underline-offset:.2em`、hover で 2px。ガイド記事の本文リンクは下線必須(`main.guide section a:not(.button)`)。ナビ・パンくず・カード見出しのリンクは下線なし・補助色で、hover で本文色/アクセント。
- 出典(`ul.sources`): .92em、補助色、`li` 間 .6em。

## 4. 余白・角丸・部品

### 角丸
| 22px | `.section` `.app-card` `.work` `.info-card` `.app-icon`(96px) |
|---|---|
| 28px / 26px | トップの吹き出しカード `.tapcard` / `.cta` |
| 18px | `.feature-grid li` `.related-card` `.show-card` スクショ画像 |
| 16px | `.faq details` `.guide-list a` `.screenshot` `.comparison-table tr`(SP) |
| 15px / 13px | アイコン 64px / 56px |
| 14px / 12px | `.audience-grid li` / `p.note` |
| 999px | ボタン・チップ・☾ ボタン(ピル) |

### 幅と余白
- コンテンツ幅 1040px(`.site-in`, `main`, `.wrap`)、左右の余白 20px(SP 16px)。
- カード内側 28px(`.section`、SP 20px)、`.app-card` 20px、`.info-card` 24px。
- 節の間: アプリ詳細 `.block{margin-bottom:44px}`、トップ `section{margin-bottom:96px}`。
- フッターは `margin-top:72px`、上に 1px 線。

### ボタン・押せる所
| 部品 | 高さ | 文字 |
|---|---|---|
| `.button` / `.app-link` / `.category-link` | min 40px(category は 36px) | 14px 700、ピル、1px 線 |
| `.button.primary` | 同上、アクセント地 + `--on-accent` | |
| ガイド記事の App Store ボタン | min 48px | 16px |
| `.button.big`(詳細ページ CTA) | min 52px | 16px |
| カード内 `.app-link` | min 34px | 13px(PC 14px) |
| トップ `.tapbtn`(ほかの困りごと) | 約 46px | 15px 700 |
| ☾ 表示切替 `.theme-toggle` | 44×44px | 15px(トップ 16px) |
| スクショ拡大 `.shot-viewer` の閉じる・前へ・次へ | 44×44px | 記号 30px、位置は等幅 16px |
| ナビ・パンくず・出典リンク | 文字 + 上下 4px の余白(24px 以上を確保) | |

- 焦点(キーボード): `a, button, summary, [tabindex]` の `:focus-visible` に `outline:3px solid var(--accent); outline-offset:3px`。暖色は使わない(明るい背景で 3:1 に届かない)。
- チップ(`.chip`): 薄いアクセント地、13px、`padding:8px 12px`。リンクのチップは `a` を全面に広げる(`.chip-link a`)。
- FAQ: `details` をカードにし、`summary` の右端に `+`/`−`(等幅)。
- スクショ: `.shot` は大きい画像へのリンク。`assets/shots.js` はスクショのあるページだけで読み、全画面の `dialog` に濃い半透明の背景と画像全体を表示する。大きい画像は選択時に読み、成功するまで元画像を使う。
- 動き: `transition .2s` のみ。`prefers-reduced-motion:reduce` で transition/animation を全部止める。

### 操作動画(`.clip`)
- 1ページに1本まで。足はかるのアプリ詳細はスクショ列の1枚目と差し替え、ガイドの操作動画は足の測り方と表のExcel変換だけで説明のそばに置く。足の測り方は広い画面でボタンの横、640px 以下でボタンの下に置く。
- `assets/clips/<名前>-<言語>.mp4` と同名の `.jpg` を使う。音声なし、1080×1350。言語が合わなければ静止画のまま。アプリ詳細は `data/app-details-overrides.json` の該当言語に `clip` の `name`(言語・拡張子を除く)と `label`(ポスターの文字と動作を説明する現地語)を書く。
- `video.clip` に `width="1080" height="1350" muted autoplay loop playsinline controls preload="none" loading="lazy"` と `aria-label` を指定する。表示前に領域を確保し、動画とポスターのパスは `data-src` と `data-poster` に置く。
- 海外サイズの15秒CMは、言語・国・靴の種類が合うガイドの最初の表より後、`#measure` のアプリ紹介に限る。英語は en-US のみ。架空の靴とサイズの目安であることを明記する。`video.clip.portrait` は 1080×1920、幅は最大280pxで中央寄せ。アプリ詳細にはCMを置かない。
- 動画のあるページだけで `assets/clip.js` を defer で読む。画面に入ってからポスターと動画を読み、標準の操作で停止・再開できるようにする。画面外では一時停止し、`prefers-reduced-motion:reduce` ではポスターだけを表示する。
- `VideoObject` は動画の公開日・説明・サムネイルを確認できた場合だけ付ける。

## 5. 明るい表示が既定・暗い表示は選択だけ

- `:root{color-scheme:light}` が既定。OS の設定(`prefers-color-scheme`)には**追従しない**。
- `assets/theme.js` がヘッダーの `nav` の末尾に ☾ ボタン(`button.theme-toggle`)を追加する。押すと `<html data-theme="dark">` を付け外しし、`localStorage['zec-theme']` に `dark`/`light` を保存(端末ごと)。
- ボタンには `aria-pressed`(暗いとき `true`)と `aria-label`(ja: 暗い表示にする/明るい表示にする、en: Use dark mode/Use light mode)と `title` を付ける。文字は `☾︎`/`☀︎`。
- 暗い表示の値は `:root[data-theme="dark"]{…}` に一か所で持つ(1 章の表)。

## 6. CSS/JS の版の印(`?v=`)

- `assets/site.css`、`assets/theme.js`、`assets/shots.js`、`assets/clip.js` の参照には `?v=YYYYMMDD` + 英字 1 文字を付ける。今回の動画専用の変更は動画のあるページだけで site.css と clip.js を `20261229c` に上げる。
- 変えたら**同じ日に上げる場所が 3 つ**: すべての HTML(`grep -rl 'v=2026' --include='*.html'`)、`scripts/update_apps_page.py` のテンプレート(site.css、theme.js、shots.js)、トップ 2 枚(`index.html`, `en/index.html` は CSS が inline なので theme.js のみ)。
- 上げたら `python3 scripts/update_apps_page.py --strict --offline` → `python3 scripts/validate_apps_pages.py` → `python3 -m unittest discover -s tests`。詳細ページのテンプレートが変わるので `tests/fixtures/app-detail-legacy-sha256.json` のハッシュを更新する。

## 7. ガイド記事の型(`guides/<topic>/` = en, `guides/<topic>/<lang>/`)

- `<html lang="…">`、`<link rel="canonical">`、全言語の `hreflang` と `x-default`(→ en)。
- JSON-LD: 記事の種類に応じた `HowTo`/`FAQPage` の `@graph` と、`Article`(`datePublished`/`dateModified`/`inLanguage`/`mainEntityOfPage`/`image`)。
- 本文は `<main class="detail guide">`: パンくず(ホーム › アプリ › 記事)→ `h1` + 冒頭段落 → 節(`section` + `h2`)→ アプリ紹介の節(`a.button.primary` を含む節は自動でカードになる)→ 出典(`h2` + `ul.sources` + `p.note`)。
- App Store リンクは `https://apps.apple.com/<storefront>/app/<slug>/id<ID>?pt=128728493&ct=g-<topic>-<lang>&mt=8`(例 `ct=g-child-foot-size-ja`)。
- ガイド一覧は `/guides/`(ja)と `/guides/en/`。記事はサイトマップにディレクトリ走査で入る。

## 8. アプリ詳細のガイド欄・トップの並び

- アプリ詳細の「使い方のガイド」欄: `data/app-details-overrides.json` の各アプリ(または `locales.<lang>`)に `guides: [{"url","title"}, …]`。FAQ の直下に全部並び、先頭の 1 本は hero のボタンにもなる。英語の guides は翻訳ページに継承しない。`validate_apps_pages.py` がリンク漏れを検査する。
- トップの「よく使われているアプリ」= `data/home-featured.json` の順(**売りたい順**、8 本: OCRコピー → 足はかる → Study Buddy → ごはんスナップ → 1枚かざる → 大きい文字メモ → 動画のスロー・倍速 → Today Ready)。各項目は `bundleId` + ja/en の `name`/`q`(困りごと)/`d`(ひとこと)。生成は `HOME_FEATURED_START/END` の間だけ。

## 9. 会社HPの方針(見た目の外の決まり)

- 代表者名・番地・`Organization` の構造化データは載せない(所在地は「東京都江東区」まで。アプリの JSON-LD にも Organization publisher を入れない)。
- 比較は「違いを示す目的」なら他社名を出してよい(アプリ詳細の `comparison`)。
- ZEC の DL 数などの数字は出さない(公開本数だけ `HOME_COUNT` で出す)。
- 「なぜこのアプリか」(`why`)はアプリ詳細の見せ場に置く。

## 10. やってはいけないこと

- ロゴ・ブランド色・アプリのアイコン・アートを変えない。トークンの値を増やさず、既存の変数で組む。
- 書体を変えない(未承認)。本文を 16px(SP)/17px(PC)より小さくしない。
- 暗い表示を既定にしない、OS 設定に自動追従させない。
- 色だけで意味を伝えない(本文リンクは下線つき)。焦点の輪郭を消さない(`outline:none` 禁止)。
- 押せる所を 24px 未満にしない(目標は 44px)。
- CSS/JS を変えたのに `?v=` を上げない。生成ページ(`apps/**`, ホームの `HOME_*` の間)を手で編集しない。
- `prefers-reduced-motion` を無視した動きを足さない。

## トップページの並べ方(2026-12-25)

- 「考え方」の3つは、ほかと同じ白いカード(角丸 22px・1px の線)。中身は 端末の中で動く / 誠実につくる / 出したあとも直し続ける。「責めない」は Study Buddy の紹介ページだけで使う。
- 「誠実につくる」の「広告は出しません」は、全アプリに広告の部品が無いことが前提。広告を入れるアプリを出すなら先にここを直す。
- 見出し(h2)と中身の間は 20px。日本語は言葉の途中で折り返さない(`word-break:auto-phrase`)。
- アプリのカードのボタンは1段。スマホ(〜560px)はアイコンを文字の左に置き、明るさの切りかえは右上に固定。
