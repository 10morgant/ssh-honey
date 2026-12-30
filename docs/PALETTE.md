# SSH Honey colour palette

Light-first, clean and neutral, with a teal accent and a designed dark mode.
Tokens: [`palette.css`](palette.css). All ratios below were measured from the values in that file (WCAG 2.x relative luminance).

## 1. Principles

- **Teal is the only brand colour.** It means "interactive or selected". Status colours (green/amber/red/blue) are never used for decoration.
- **Neutrals carry the structure.** Cool grey with a faint blue-green cast, so surfaces feel related to the accent.
- **Colour never works alone.** Every status, series and event kind also has a label, icon, shape, or position.
- **Components use semantic tokens only** (`--surface`, `--text-muted`, `--accent`…). Raw scales (`--teal-600`) are for the palette file itself.

## 2. Tonal scales

### Teal (brand/accent)
| 50 | 100 | 200 | 300 | 400 | 500 | 600 | 700 | 800 | 900 | 950 |
|---|---|---|---|---|---|---|---|---|---|---|
| `#effcfa` | `#cdf7f1` | `#9aeee3` | `#62dfd1` | `#2fc7b9` | `#14aa9e` | `#0d8a82` | `#0b6e69` | `#0f5755` | `#114745` | `#062b2b` |

### Neutral (cool grey)
| 0 | 50 | 100 | 200 | 300 | 400 | 500 | 600 | 700 | 800 | 850 | 900 | 950 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `#ffffff` | `#f6f8f9` | `#eceff1` | `#dde2e6` | `#c4ccd2` | `#97a3ac` | `#66737d` | `#4f5c66` | `#3b4650` | `#29333b` | `#20282f` | `#171d23` | `#0d1216` |

### Status hues (light end for backgrounds, dark end for text, mid for icons/fills)
| Hue | 50 | 100 | 300 | 400 | 600 | 700 | 900 | 950 |
|---|---|---|---|---|---|---|---|---|
| Green | `#eefaf2` | `#d3f1de` | `#80d8a3` | `#4cc27b` | `#1a7f45` | `#17663a` | `#0f3b23` | `#082414` |
| Amber | `#fff8e8` | `#feecc2` | `#f7c862` | `#eeae2b` | `#9a5f00` | `#7a4a00` | `#432900` | `#2a1a00` |
| Red | `#fff1ef` | `#ffdcd7` | `#fba79c` | `#f27d6e` | `#c23a2b` | `#9c2c20` | `#521711` | `#33100c` |
| Blue | `#eff6ff` | `#d9e8ff` | `#9cc2fb` | `#6ba2f4` | `#2c64c6` | `#234fa0` | `#14295a` | `#0c1a3b` |

## 3. Semantic mapping

| Token | Light | Dark | Use |
|---|---|---|---|
| `--bg` | neutral 50 | neutral 950 | Page background |
| `--surface` | neutral 0 | neutral 900 | Cards, tables, panels |
| `--surface-raised` | neutral 0 + shadow | neutral 850 | Popovers, menus, sticky bars (dark mode shows elevation by lightness, not shadow) |
| `--surface-sunken` | neutral 100 | `#0a0e11` | Table header, code/command blocks, inputs' wells |
| `--text` | neutral 900 | neutral 100 | Body and headings |
| `--text-muted` | neutral 600 | neutral 400 | Secondary text, timestamps, captions |
| `--text-on-accent` | neutral 0 | neutral 950 | Text on accent fills |
| `--border` | neutral 200 | neutral 800 | **Decorative** dividers and card edges only |
| `--border-control` | neutral 500 | neutral 500 | Input, button, checkbox boundaries (must stay ≥ 3:1) |
| `--accent` | teal 700 | teal 400 | Primary buttons, active nav, selected state, links |
| `--accent-hover` | teal 800 | teal 300 | Hover / pressed |
| `--accent-subtle` | teal 50 | `#0c3534` | Selected row, active nav background |
| `--accent-text` | teal 700 | teal 300 | Accent-coloured text |
| `--focus` | teal 600 | teal 300 | 2px focus ring, 2px offset |
| `--{success,warning,error,info}-bg` | 50 | 950 | Alert / badge background |
| `--{…}-text` | 700 | 300 | Text on the matching background |
| `--{…}-solid` | 600 | 400 | Icons, dots, borders, progress fills |

Honeypot-specific suggestions: **error** red for "command executed" (highest attacker engagement), **info** blue for login attempts, **neutral** for plain connections, **success** green only for "live / connected". Always keep the text label.

## 4. Contrast matrix

Requirements: text 4.5:1 · large text and UI components 3:1 · decorative 1:1.

| Pair | Light | Dark | Need |
|---|---|---|---|
| `text` on `bg` | 15.94 | 16.30 | 4.5 |
| `text` on `surface` | 16.98 | 14.71 | 4.5 |
| `text-muted` on `surface` | 6.87 | 6.59 | 4.5 |
| `text-muted` on `bg` | 6.45 | 7.31 | 4.5 |
| `text-muted` on `surface-sunken` | 5.95 | 7.52 | 4.5 |
| `text-on-accent` on `accent` | 6.09 | 8.96 | 4.5 |
| `text-on-accent` on `accent-hover` | 8.35 | 11.65 | 4.5 |
| `accent-text` on `surface` | 6.09 | 10.51 | 4.5 |
| `accent-text` on `accent-subtle` | 5.79 | 8.25 | 4.5 |
| `focus` on `surface` / `bg` | 4.22 / 3.96 | 10.51 / 11.65 | 3 |
| `border-control` on `surface` / `bg` | 4.87 / 4.57 | 3.49 / 3.87 | 3 |
| `accent` as a fill on `surface` | 6.09 | 8.08 | 3 |
| `success-text` on `success-bg` | 6.53 | 9.64 | 4.5 |
| `warning-text` on `warning-bg` | 7.07 | 10.75 | 4.5 |
| `error-text` on `error-bg` | 6.83 | 9.10 | 4.5 |
| `info-text` on `info-bg` | 7.15 | 9.39 | 4.5 |
| `success/warning/error/info-solid` on `surface` | 5.04 / 5.24 / 5.34 / 5.61 | 7.53 / 8.67 / 6.42 / 6.55 | 3 |
| `border` on `surface` (decorative) | 1.30 | 1.32 | n/a |

Rules that follow from this:
- Never put `--border` on an input or button; it is intentionally below 3:1.
- Never use `--text-muted` on `--accent-subtle` or status backgrounds without re-checking.
- Don't use teal 500 or lighter as text on a light surface (it fails 4.5:1).

## 5. Dark mode

Designed, not inverted:
- **Elevation by lightness:** bg 950 → surface 900 → raised 850. No drop shadows.
- **Off-white text** (neutral 100, not pure white) to reduce glare.
- **Accent lightens** (teal 700 → 400) and status colours shift to their 300/400 steps so they don't vibrate on dark.
- **Status backgrounds** become very dark tints (950) with 300-step text.
- **Control borders** stay neutral 500 (3.49:1 on surface, passes).
- **Activation:** automatic via `prefers-color-scheme`, plus a manual override with `data-theme="light"` or `"dark"` on `<html>`. Persist the choice and keep the toggle reachable by keyboard.
- Respect `prefers-contrast: more` (stronger borders and muted text, already in `palette.css`).

## 6. Data visualisation

**Categorical (max 5 series):**

| Token | Light | on surface | Dark | on surface |
|---|---|---|---|---|
| `--viz-1` teal | `#0b7f78` | 4.86 | `#2fc7b9` | 8.08 |
| `--viz-2` orange | `#c4560a` | 4.48 | `#f29a5c` | 7.73 |
| `--viz-3` blue | `#2c64c6` | 5.61 | `#5f98f2` | 5.87 |
| `--viz-4` magenta | `#a8287f` | 6.41 | `#f7a8d8` | 9.34 |
| `--viz-other` grey | `#3b4650` | 9.64 | `#c4ccd2` | 10.45 |

All are ≥ 3:1 against the surface. "Other" is deliberately very dark (light) or very light (dark), so it differs from the hues by **lightness**, which is what keeps it separable for red-green colour blindness.

**Colour-blindness simulation** (minimum pairwise ΔE, CIELAB; below ~10 means "close"):

| Mode | Light | Dark |
|---|---|---|
| Normal vision | 34.2 | 38.7 |
| Protanopia | 21.5 | 7.9 |
| Deuteranopia | 6.5 | 5.4 |
| Tritanopia | 13.5 | 20.8 |

Deuteranopia is the weak spot: the closest pairs (teal/magenta in light, magenta/other in dark) are distinguishable but not comfortably so. **Therefore:** label series directly on the chart, use markers or dash patterns for lines, keep to ≤ 5 series, and don't rely on colour to separate adjacent bars.

**Sequential** (low → high, e.g. heatmaps, the connections-over-time bars): `--viz-seq-1…5`, teal 100 → 900 in light, reversed in dark so that "more" is always "more contrast against the surface". For the single-series bar chart, use `--viz-1`.

**Grid and axes:** `--viz-grid` (decorative, low contrast); axis labels `--text-muted`.

## 7. Usage guidelines

| Do | Don't |
|---|---|
| Use `--accent` for one primary action per view | Use teal for status or decoration |
| Pair status colour with an icon or text | Show success/error by hue alone |
| Use `--border-control` on inputs and buttons | Use `--border` on inputs |
| Use `--surface-raised` for overlays in dark mode | Add shadows in dark mode |
| Write colours as tokens in components | Hard-code hex or reference raw scales |
| Test any new foreground/background pair | Assume a lighter or darker step also passes |

## 8. Applying it

Applied. `index.html` links `/palette.css` (served by `main.py`, behind auth) and uses only semantic tokens; no hard-coded colours remain in its CSS. Control borders now pass (4.87:1 light, 3.49:1 dark).

- **Theme:** follows the system setting by default. The sidebar toggle overrides it and stores the choice in `localStorage` (`theme`). An inline script in `<head>` applies it before first paint to avoid a flash.
- **Deploying:** any Dockerfile must copy `palette.css` alongside `index.html` and `main.py`.
