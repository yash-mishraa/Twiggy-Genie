# Twiggy Genie · Developer handoff

## Next.js App Router

1. Copy `logos/`, `assistant/`, `illustrations/`, `icons/`, and `decor/` to `public/brand/`.
2. Copy `app/favicon.ico` to your Next.js `app/favicon.ico`, `app/favicon.svg` to `app/icon.svg`,
   and `app/apple-touch-icon.png` to `app/apple-icon.png`. Keep 192 px, 512 px and the 512 px
   maskable icon under `public/brand/app/` and reference them from `app/manifest.ts`.
3. Load `Fraunces` and `Inter` with `next/font/google`. Use Fraunces 400 for display,
   Inter 400–600 for UI, and `font-variant-numeric: tabular-nums` for prices.
4. Import `tokens.css` in your global stylesheet. Set `data-theme="dark"` on the root
   for the dark token values. Use dark Juniper ink on Sage or Apricot. Pair status colours with labels.
5. Use plain `<img>` or `next/image` with explicit width and height and appropriate alt text.
   When using these interface icons inline, they inherit `currentColor`; label the interactive parent.

## Logo geometry and usage

- Primary lockup: 291 × 64 SVG, including a 64-unit symbol box, 8-unit gap and wordmark.
- Stacked: 216 × 151 SVG. Wordmark: 216 × 48 SVG. Symbol: 100 × 100 SVG.
- Keep clear space equal to ¼ of the symbol box height on each side. Minimum width:
  120 px horizontal, 96 px stacked or wordmark, 24 px full symbol.
- Do not rotate, stretch, retype, recolour, or place over a busy background.
- SVG logos contain outlined text and transparent backgrounds. PNG counterparts are transparent.

## Other files

- `icons/`: 24 × 24 SVG masters; render at 16, 20, 24 or 32 px.
- `assistant/`: 100 × 100 avatar/profile SVG + PNG; 300 × 200 state SVGs.
- `illustrations/`: 300 × 200 transparent SVGs.
- `decor/`: 260 × 160 SVG elements and repeat tile.
- `app/`: 16, 32, 48, 64, 180, 192, 512 and 1024 px, in SVG and PNG; multi-resolution ICO.
  The rounded 32 px SVG uses the simplified mark; Apple and install icons use a full-bleed background.
- `social/`: 1080 × 1080, 1080 × 1350, 1080 × 1920 and 1200 × 630 SVG + PNG campaign art.
  Edit headline copy in Figma; SVG export lettering is outlined for predictable appearance.
- `tokens.css` and `tokens.json`: exact colour values and type specifications.

Thinking uses three 1.4 s staggered beats (150 ms between dots). Preserve the visible
state label, and switch to static dots for reduced motion.


### Type scale

- Display: Fraunces 400, 80/82 px, -3 px tracking.
- H1: Fraunces 400, 60/64 px, -2 px tracking.
- H2: Fraunces 400, 44/48 px, -1.6 px tracking.
- H3: Fraunces 400, 34/38 px, -0.9 px tracking.
- H4: Fraunces 400, 28/32 px, -0.5 px tracking.
- H5: Fraunces 400, 22/28 px, -0.25 px tracking.
- H6: Fraunces 400, 18/24 px, 0 px tracking.
- Body large: Inter 400, 18/28 px, 0 px tracking.
- Body medium: Inter 400, 16/24 px, 0 px tracking.
- Body small: Inter 400, 14/22 px, 0 px tracking.
- Label: Inter 600, 14/20 px, 0.2 px tracking.
- Button: Inter 600, 14/20 px, 0 px tracking.
- Caption: Inter 500, 14/20 px, 0.1 px tracking.
- Price: Inter 600, 20/28 px, 0 px tracking.
