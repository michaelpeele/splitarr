# Splitarr favicon concepts — static review

Static mockups only. No app files changed. No icon applied.

Gallery: `/mockups/favicon/` (sandbox: `http://localhost:8011/mockups/favicon/`).

## Options

| # | Name | Preview | Full-size board | Direction |
|---|------|---------|-----------------|-----------|
| 01 | Split Frame | [PNG](screenshots/split-frame.png) | [SVG](split-frame.svg) | Two dark square frames, centered scissor, green cut line |
| 02 | Film Strip Cut | [PNG](screenshots/film-strip-cut.png) | [SVG](film-strip-cut.svg) | Perforated film-strip squares split by green scissor blades |
| 03 | Minimal Scissor S | [PNG](screenshots/minimal-scissor-s.png) | [SVG](minimal-scissor-s.svg) | Curved scissor silhouette with S negative space, green accent |
| 04 | App Tile | [PNG](screenshots/app-tile.png) | [SVG](app-tile.svg) | Rounded black tile, subtle green border, film-strip blocks and scissor |
| 05 | High Contrast Mark | [PNG](screenshots/high-contrast-mark.png) | [SVG](high-contrast-mark.svg) | Thick grey scissor, green cut, bold squares for 16 px clarity |
| 06 | Cinema Split | [PNG](screenshots/cinema-split.png) | [SVG](cinema-split.svg) | Angled film-frame squares, diagonal scissor, compact badge |

Every board shows the mark at browser sizes 16 px, 32 px, 64 px and as an iOS home-screen tile at 180 × 180 px.

## Palette

| Token | Hex |
|-------|-----|
| Background | `#0d0d0d` |
| Panel | `#1a1a1a` |
| Text | `#e0e0e0` |
| Primary green | `#2e7d32` |
| Hover green | `#388e3c` |

Flat shapes only. No gradients, movie logos, anime themes, or cream/gold styling.

## Planned `frontend/index.html` head tags (apply only after approval)

```html
<link rel="icon" type="image/svg+xml" href="/favicon.svg" />
<link rel="apple-touch-icon" sizes="180x180" href="/apple-touch-icon.png" />
<meta name="theme-color" content="#0d0d0d" />
<meta name="apple-mobile-web-app-capable" content="yes" />
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent" />
<meta name="apple-mobile-web-app-title" content="Splitarr" />
```

Approved concept becomes `frontend/public/favicon.svg` (or the matching SVG exported to PNG for `frontend/public/apple-touch-icon.png`). No tag or asset lands in the app before explicit approval.

## Approval flow

1. Open `/mockups/favicon/`.
2. Tick **Approve** for each preferred option, or **Select all**.
3. Click **Copy approval list** and paste the result in review.
4. After approval, convert the winning board's icon to final favicon assets and add the head tags above.
