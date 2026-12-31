# AeroSentinel — Design Reference

This document records the visual and interaction design language of the AeroSentinel
Drone Security Analyst application. The design closely replicates the **Jocata**
reference aesthetic (professional fintech trust), applied consistently across every
page. Jocata is used as a **design reference** for layout, palette, typography and
professional appearance — no logos, copy, illustrations or proprietary assets are
cloned.

## 1. Design intent

The product is a **security operations** tool for drone surveillance. It reads as
trustworthy, precise and calm — a "command console" aesthetic — while remaining
approachable for a non-technical operator. The Jocata fintech aesthetic is
faithfully applied: a deep-navy hero with electric-blue accent, generous
whitespace, pill CTAs, icon-card grids and a numbered "how it works" flow. The
design system is implemented as a single Tailwind theme so every page shares one
look.

## 2. Colour system

The palette replicates the Jocata fintech trust conventions. The live Jocata site
is a JS-rendered app, so **exact source HEX values were not directly extractable**;
the tokens below are a faithful derivation of the reference aesthetic, applied
consistently via `frontend/tailwind.config.js`.

| Token | Role | Value |
|-------|------|-------|
| `navy-950` | Deep hero background | `#050E22` |
| `navy-900` | Primary dark, header accents | `#0A1E3F` |
| `navy-800` | Hover surfaces | `#0E2A52` |
| `navy-700` | Active/dark hover | `#16396B` |
| `navy-600` | Dark button border | `#1D4F86` |
| `brand-600` | Primary actions, links | `#1D4ED8` |
| `brand-500` | Accent / icons | `#2B62E0` |
| `brand-400` | Hero accent text | `#79A3FF` |
| `brand-50/100` | Subtle surfaces | `#EAF1FF` / `#D8E4FB` |
| `success` | Positive states, "no alert" | `#16A34A` (green) |
| `success-50` | Success surface | `#E8F5EE` |
| `danger` | Alerts, high severity | `#B3261E` (red) |
| `danger-50` | Danger surface | `#FBEAE8` |
| `warning` | Medium severity | `#8A5A00` (amber) |
| `ink-900` | Primary text | `#1A2332` |
| `ink-800` | Body text | `#334155` |
| `ink-700` | Secondary text | `#475569` |
| `ink-500` | Muted text | `#64748B` |
| `ink-400` | Placeholder/disabled | `#94A3B8` |
| `ink-200` | Scrollbar / hairlines | `#E2E8F0` |
| `line` | Borders | `#E6EAF2` |
| `canvas` | Panel background | `#F5F7FB` |
| `surface` | Card background | `#FFFFFF` |

Rationale: deep navy + electric blue is the fintech trust palette (conveying
authority and stability, appropriate for security); green/amber/red map to the
alert severity taxonomy; neutral inks keep dense data readable.

## 3. Typography

- **Display / headings:** **Sora**, weights 600–800, tracking-tight — used for
  hero headlines, section titles and stat values.
- **Body / UI:** **Inter**, weights 400–700, 14–15px.
- **Monospace:** for telemetry values, IDs, timestamps (`ui-monospace,
  "SF Mono", Menlo, monospace`) to signal "machine data".
- Headline sizes scale from ~60px (hero) → 48/36 (sections) → 24/20/16px.
- Self-hosted with `@fontsource/inter` and `@fontsource/sora` (Latin subsets, imported in `src/main.tsx`); no external font CDN, so offline/sandboxed rendering is identical.

## 4. Layout & components

### 4.1 Landing page (Jocata-faithful)
- Hero: deep-navy background with a radial electric-blue glow, decorative grid
  texture, a badge eyebrow, a **two-line uppercase headline** with an electric-blue
  accent line, subtitle, and a primary pill CTA ("Get Started") + secondary
  outline CTA. Hero image is a professional, on-brand visual (`public/hero.jpg`).
- Overview strip: three stat cards.
- Capability grid (4 icon-cards with lift-on-hover).
- "How it works" **numbered 5-step process** with connecting arrows.
- "Trust" verification grid (green checkmark rows).
- Closing CTA band + a full footer with developer credit.

### 4.2 Navigation (hub-and-spoke)
- A slim **app header** on authenticated pages: navy brand mark + current page
  title + monitoring status pill + user email + logout.
- **No permanent all-features sidebar.** Feature access flows through the
  Features Hub.
- Feature workspaces are centred, content-max-width (`max-w-page`, 1200px) panels.

### 4.3 Feature workspaces
- A `PageHeader` (back link + title + description + optional actions) at the top
  of every workspace, using the `font-display` Sora treatment.
- Cards, tables, stat tiles and charts use a consistent 8px spacing scale and
  rounded corners (16–24px, `rounded-2xl`/`3xl`).
- Status is conveyed with coloured dots/badges (success/warning/danger).

### 4.4 Data display
- Telemetry uses monospace values in a grid of stat tiles.
- Frame grids show thumbnails with caption + object chips.
- Alerts use severity badges and acknowledge actions.
- The analyst chat uses a two-pane layout (conversation list + transcript)
  with tool-call chips for transparency.

## 5. Iconography

- **Lucide** line icons throughout (camera, video, shield, radar, bot, etc.),
  16–24px, current-color.
- Icons carry semantic meaning (e.g. shield for alerts, radar for monitoring,
  bot for analyst) — no decorative iconography.

## 6. Interaction & states

- All async actions show loading states (skeleton/spinner) and success/error
  banners — no silent failures.
- Destructive or state-changing actions (stop monitoring, acknowledge alert,
  load scenario) are explicit button clicks.
- The AI analyst clearly shows the **tools used** so answers are auditable.
- Simulated data is always labelled (a `SIMULATED` badge/notice) so operators
  are never misled.

## 7. Responsive behaviour

- Desktop-first, fluid down to tablet; mobile (375px) collapses grids to
  single column and keeps the header usable. Verified at 375px in the E2E suite.

## 8. Accessibility & polish

- Semantic HTML (`nav`, `main`, `button`, `input`, `table`) and ARIA labels
  where needed for the testing library and screen readers.
- Adequate contrast against the navy/neutral palette.
- Focus states on interactive elements (visible focus rings on the brand colour).
- Subtle reveal/lift animations (`fade-up`, `fade-in`, card lift) for polish.
