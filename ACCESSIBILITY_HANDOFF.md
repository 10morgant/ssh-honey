# SSH Honey dashboard: accessibility handoff

Target: WCAG 2.2 AA. Scope: `index.html` (single-page, hash-routed) and the API shapes it consumes.
Routes: `#/` Overview · `#/sessions` Sessions · `#/sessions/{id}` Session detail · `#/settings` Settings.
Theme: dark only. Measured ratios below were computed from the palette tokens.

Status key: ✅ built and verified · 🔧 required change before ship · 🔍 needs manual testing.

## 1. Specification

### 1.1 Global shell

| Element | HTML / ARIA | Keyboard | Screen reader | Status |
|---|---|---|---|---|
| Sidebar | `<nav aria-label="Main">` containing three `<a>` | Tab through links; Enter follows | "Main, navigation"; each link announces its `aria-label` | ✅ |
| Current page link | `aria-current="page"` on the active link | n/a | "Overview, current page, link" | ✅ |
| Tooltip labels | CSS `::after` from `data-label`, shown on hover and focus | Appears on focus | Hidden from AT (the `aria-label` is the real name) | 🔧 Must be dismissible with Esc and stay visible while hovered (1.4.13). Currently neither. |
| Connection status dot | `role="status"`, `aria-label` = Live / Reconnecting | n/a | Announced on change | 🔧 Colour-only visually. Add a shape or text equivalent, and don't announce on every reconnect retry (limit to the first failure and recovery). |
| `<main id="view" tabindex="-1">` | Landmark | Programmatic focus target | — | 🔧 Never focused today. See 1.2. |
| Skip link | None | — | — | Not needed (three-link nav) but keep nav before `<main>`. |

### 1.2 Route changes (the biggest gap)

Hash navigation replaces the DOM silently. Screen reader users get no signal and focus is lost.

Required behaviour after every `route()`:
1. `document.title` updated (✅ already done).
2. Move focus to the page `<h1>` (give it `tabindex="-1"`), not to `<main>`.
3. Browser Back/Forward must land focus on the same heading.
4. Don't scroll-jump if focus is already inside the new view (initial load).

### 1.3 Overview

| Element | Spec | Status |
|---|---|---|
| Time range switch | `role="group"` + `aria-label="Time range"`; three `<button aria-pressed>`. Space/Enter toggles. Tab, not arrow keys, moves between them. | ✅ |
| Changing range | Updates content in place. Announce via a polite live region: "Showing last 30 days: 1,204 connections." Focus stays on the pressed button. | 🔧 No announcement yet |
| Connection chart | Currently `role="img"` with one summary label. Bar values exist only in mouse `title` tooltips. | 🔧 Provide a text alternative with the full series: a visually hidden `<table>` (caption "Connections per hour/day/week", columns Period / Connections), or a "View as table" toggle. `title` tooltips are not sufficient (1.1.1, 1.4.13, 2.1.1). |
| Bars | Single-hue, one series. Position and height carry meaning, not colour. | ✅ |
| Metric cards | Label + value in one text flow. Reading order must be label then value. | ✅ Verify DOM order. |
| Rank lists | Name, count, bar. The bar track has `role="img"` plus a label repeating the count, which duplicates the text. | 🔧 Make the track `aria-hidden="true"`; the name and count already convey it. |
| Block button (in rank rows) | Name is only "Block". | 🔧 Needs a unique name: `aria-label="Block 203.0.113.4"`. Replace `alert()` with an inline live-region message plus an Undo path; `alert()` steals focus and blocks the page. |
| Live refresh | Whole page body is rebuilt about 1s after any event. | 🔧 Rebuild destroys keyboard focus and screen-reader position. Either (a) diff and update text nodes in place, or (b) don't refresh while focus is inside the view and show a "New activity · Refresh" button. Never re-render under a user who is reading. |

### 1.4 Sessions table

| Element | Spec | Status |
|---|---|---|
| Table | `<table>` with a visible or `sr-only` `<caption>` ("Sessions, newest first, 1–25 of 30"). `<th scope="col">` on all headers. | 🔧 Caption missing; `scope` ✅ |
| Row activation | Whole row is clickable (mouse convenience); the real control is the `#id` link in column 1. Row `onclick` must not be the only path. | ✅ Link is keyboard reachable. The link text is only "#12", so add `aria-label="Session 12 from 203.0.113.4, 2 commands"` or make cell text longer. |
| Scroll container | `.table-wrap { overflow-x: auto }` | 🔧 Add `tabindex="0"`, `role="region"`, `aria-label="Sessions table"` so keyboard users can scroll it (2.1.1) |
| Filter input | `<input type="search">` with `aria-label`. 250ms debounce. | 🔧 Announce result count via live region on change (currently only visible text). Add a visible label or keep `aria-label` and ensure placeholder is not the only cue. |
| "Only sessions with commands" | Native checkbox wrapped in `<label>` | ✅ |
| Pager | Previous/Next `<button>`, `disabled` at ends | 🔧 After activating, focus stays on the button, but if it becomes disabled focus is lost to `<body>`. Move focus to the table caption or first row. Announce the new range. |
| Empty / error rows | Single `<td colspan>` | ✅ Should be announced via the same live region. |
| Activity tag | Coloured dot plus text ("2 commands") | ✅ Colour is not the only signal (1.4.1). |

### 1.5 Session detail

| Element | Spec | Status |
|---|---|---|
| Breadcrumb | `<a href="#/sessions">← All sessions</a>`. The arrow is decorative. | 🔧 Wrap the arrow in `aria-hidden="true"`. |
| Heading | `<h1>Session #12</h1>`, focused on load (1.2) | 🔧 |
| Facts | Label/value pairs in `div`s | 🔧 Use `<dl><dt><dd>` so pairs are associated |
| Timeline | A list of events. Currently `div`s. | 🔧 Use `<ol>` and `<li>`. Time, event type, and data must read in that order: "10:42:03, Login attempt, user root password 123456". |
| Event dots | Colour-coded dots (violet = login, red = command) | ✅ Redundant with the visible kind label. Keep the label. |
| Command text | Monospace, `$` prefix via CSS `::before` | 🔧 Generated content is inconsistently announced; treat `$` as decorative and make sure the command itself is in real text. |
| Captured data | Always set via `textContent` (verified: `<b>pw</b>` renders literally). | ✅ Hostile strings: very long values wrap (`overflow-wrap:anywhere`); control characters and RTL overrides should be neutralised (see risks). |
| Block this IP | Same pattern as 1.3 | 🔧 |

### 1.6 Settings form

| Element | Spec | Status |
|---|---|---|
| Fields | Each has `<label for>` ✅. Hints (`.hint`) | 🔧 Link hints with `aria-describedby` |
| Number inputs | `min=1`, `type=number` | 🔧 Mouse-wheel and arrow changes are easy to trigger by accident; add `inputmode="numeric"`; validate on submit |
| Blocked IPs textarea | Label is `sr-only` | ✅ Add a visible hint "One IP per line" via `aria-describedby` |
| Command rows | Inputs named "Command" / "Output" and button "Remove command", identical on every row | 🔧 Make unique: `aria-label="Command 3"`, "Output for whoami", "Remove whoami". Wrap rows in `role="group"` with a label. |
| Add / Remove row | Remove moves focus to the next row's command input, or "Add command" if none left. Add moves focus to the new row's command input. | 🔧 Not implemented |
| Save | `<form onsubmit>`; message in `role="status"` | ✅ Announces "Saved." |
| Errors | Server returns text like "Wrong name or type: x"; shown beside the Save button | 🔧 Needs `role="alert"` or focus move, and field-level `aria-invalid` + `aria-describedby` where the field is known (3.3.1, 3.3.3) |
| Unsaved changes | None | 🔧 Warn on navigating away with unsaved edits |
| Sticky save bar | `position: sticky; bottom: 0` | 🔍 Check it doesn't obscure focused fields at 200–400% zoom (2.4.11) |

## 2. Visual specification

Measured contrast (palette in `:root`):

| Pair | Ratio | Requirement | Result |
|---|---|---|---|
| Body text on panel | 15.67 | 4.5 | ✅ |
| Muted text on panel / page / raised | 6.61 / 7.14 / 6.08 | 4.5 | ✅ |
| Muted text on table header bg | 6.86 | 4.5 | ✅ |
| Accent (amber) on panel | 8.89 | 4.5 | ✅ |
| Green / red / violet on page or panel | 11.0 / 7.5 / 7.0 | 4.5 | ✅ |
| Primary button text on button bg | 10.28 | 4.5 | ✅ |
| Focus ring (amber) on page | 9.60 | 3.0 | ✅ |
| Chart bars on panel | 8.89 | 3.0 | ✅ |
| **Input / button borders (`--line`) on panel** | **1.40** | **3.0 (1.4.11)** | 🔧 **Fails.** Raise input, textarea, `.btn`, and segmented-control borders to about `#5f7384` or lighter. Card borders may stay subtle (decorative). |
| Rank-bar track on panel | 1.25 | n/a | Decorative; the bar fill and text carry the data |

Other visual requirements:
- Minimum text is 10–11px in several places (table headers, tags, timestamps). Use `rem`, so user font-size settings apply, with a 12px floor. 🔧
- Colour is never the only signal for state, kind, or activity (1.4.1). ✅ Verified for tags and timeline. 🔧 Fix the status dot.
- Focus indicator is a 2px amber outline with 2px offset on every interactive element ✅. Ensure it isn't clipped by `overflow:hidden` on cards (table cards and `.facts`). 🔍
- Motion: only an opacity/filter transition on bars (hover), already wrapped in `prefers-reduced-motion: no-preference`. ✅ Add no new animation without the same guard.
- Dark only. Add `prefers-contrast: more` (stronger borders) and consider `forced-colors` support: bars and dots vanish in Windows High Contrast unless they use `forced-color-adjust` or `CanvasText`/`Highlight` borders. 🔧

## 3. Responsive / adaptive

| Condition | Expected |
|---|---|
| ≤ 860px | Two-column grids collapse to one; metric cards become a three-up row |
| ≤ 560px | Sidebar narrows to 52px, tooltips disabled, timeline rows stack (time + kind, then data) |
| 200% zoom (≈640px CSS width) | No horizontal page scroll; tables scroll inside their own focusable region only |
| 400% zoom (≈320px CSS width) | Same; nothing clipped; the sticky save bar must not cover the focused input |
| Text spacing override (1.4.12) | No clipped text in cards, buttons, tags |
| Touch | Sidebar links are 42px (38px small screens), ≥ 24px target minimum (2.5.8) ✅. Small buttons (`.btn.small`, "Block") are about 22px tall. 🔧 Increase to 24px minimum, with padding if needed. |

## 4. Test cases

### Keyboard
1. Load `/`. Press Tab once. Expect the first sidebar link focused with a visible ring and its tooltip visible.
2. Press Esc while a tooltip is showing. Expect it to dismiss (after fix).
3. Activate "Sessions" with Enter. Expect the URL to change, the page title to read "Sessions · SSH Honey", and focus to land on the `h1`.
4. Press Back. Expect focus on "Overview" `h1`.
5. On Sessions, Tab to the first `#id` link, press Enter. Expect the detail page with focus on its `h1`.
6. On the table at 400% zoom, Tab to the scroll region and scroll horizontally with arrow keys.
7. Activate "Next". Expect the range text to update and focus to remain somewhere sensible, not on `<body>`.
8. Overview: tab onto a Block button and wait 5s while events arrive. Focus must not be lost or reset.
9. Settings: Add command → focus on new Command input. Remove a row → focus on next row or "Add command".
10. Settings: submit invalid values → focus or announcement reaches the error.

### Screen reader (NVDA + Firefox, VoiceOver + Safari, TalkBack)
1. Navigate by landmarks: expect "Main navigation" and "main".
2. Navigate by headings: expect one `h1` per page, `h2` for cards, `h3` only if nested.
3. On Overview, read the chart alternative. Expect the same values a sighted user can hover. Pass requires the full series.
4. Switch range. Expect an announcement with the new total.
5. Sessions table: navigate by table keys. Expect column headers announced per cell and the caption read on entry.
6. Open a session with a password such as `<script>alert(1)</script>`. Expect it read as literal text, not executed.
7. Timeline: expect an ordered list of N items, each reading "time, type, content".
8. Settings: expect every field to announce its label, hint, and invalid state. Command rows must be distinguishable.
9. Trigger a save failure. Expect an immediate announcement.

### Visual / contrast
1. Verify all rows in the contrast table above with a contrast tool in the browser.
2. Raise `--line` to meet 3:1 on controls; re-measure.
3. Enable Windows High Contrast / `forced-colors`. Bars, dots, and focus ring must remain visible.
4. Check at `prefers-reduced-motion: reduce`. No motion.

### Zoom / reflow
1. 200% and 400%: no horizontal scrolling outside tables; no overlap; sticky save bar doesn't hide focus.
2. Browser text-only zoom to 200%: no truncation of labels or buttons.

### Automated
Run axe-core or Lighthouse on all four routes (the session detail needs a seeded database). Expect zero violations. Automation won't catch focus management, announcement quality, or chart usefulness. The tests above cover those.

## 5. WCAG mapping

| Requirement | Criteria |
|---|---|
| Chart text alternative; hidden data table | 1.1.1, 1.3.1 |
| `<dl>`, `<ol>`, table caption/scope, landmarks | 1.3.1, 2.4.1 |
| Reading order of cards and timeline | 1.3.2 |
| Colour not the sole signal | 1.4.1 |
| Text contrast | 1.4.3 |
| Reflow at 400%; text spacing | 1.4.10, 1.4.12 |
| Border contrast for controls; chart contrast | 1.4.11 |
| Dismissible/hoverable tooltips | 1.4.13 |
| Keyboard access (scroll regions, row actions) | 2.1.1 |
| No keyboard traps; focus preserved across live refresh | 2.1.2, 2.4.3 |
| Page titles, headings, descriptive link/button names | 2.4.2, 2.4.6, 2.4.4 |
| Visible focus, not obscured | 2.4.7, 2.4.11 |
| Target size | 2.5.8 |
| Status messages (range change, results, save, connection) | 4.1.3 |
| Labels, error identification and suggestion | 3.3.1, 3.3.2, 3.3.3 |
| Unique names for repeated controls | 2.4.6, 4.1.2 |
| No unexpected focus change or context change | 3.2.1, 3.2.2 |
| Redundant entry and unsaved-change warning | 3.3.7 (informative) |
| Reduced motion | 2.3.3 (AAA, informative) |

## 6. Risks and recommended approaches

| Risk | Why it matters | Approach |
|---|---|---|
| Whole-DOM live refresh | Destroys focus and AT position every second under attack load | Patch in place, or pause and offer a manual refresh. Highest priority. |
| Hash-routed SPA | No native page load, so no focus reset or announcement | Central `route()` hook sets title, focus, and live message. Add a regression test. |
| Chart accessibility | `title` is mouse-only. A `role="img"` hides the data. | Hidden table plus summary text. Keep the visual bars simple. |
| Hostile captured text | Attackers control usernames, passwords and commands: very long strings, control characters, bidi overrides, lookalikes | Already `textContent` only (no XSS). Also strip or visibly escape control and bidi characters (e.g. render `\u202e`), cap display length with "Show full", and let wrapped strings be read letter by letter via `lang="zxx"`-style treatment where appropriate. 🔍 |
| `alert()` for blocking | Modal, steals focus, not announced consistently | Inline live message |
| Custom tooltip via CSS only | Fails 1.4.13, not touch-friendly | Use an accessible tooltip pattern or drop it, since icons already have `aria-label` |
| Colour palette is a single dark theme | Some users need light or high-contrast | Add `prefers-color-scheme: light` and `prefers-contrast` tokens later; not blocking |
| Credentials displayed on screen | Passwords tried by attackers can include real ones; screen sharing or shoulder-surfing and AT output (speech is audible) | Consider a "mask credentials" preference, default off, announced as a toggle (privacy control) |
| Automated tests can't judge announcement quality | | Manual screen-reader pass is mandatory |
| Mixed timestamp formats | `toLocaleString` varies by locale | Use `<time datetime>` with full ISO value for AT and a visible localised format |

## 7. Definition of done

- [ ] Every item marked 🔧 in sections 1–3 is fixed, or has a recorded and approved exception.
- [ ] Focus moves to the page `h1` on every route change; Back/Forward verified.
- [ ] Live refresh never moves or drops focus (test case Keyboard 8).
- [ ] Chart data is available as text and matches the visual.
- [ ] Input and button borders meet 3:1; re-measured and logged.
- [ ] All repeated controls have unique accessible names.
- [ ] Status changes (range, filter, page, save, block, connection) are announced via a live region.
- [ ] Tooltips meet 1.4.13 or are removed.
- [ ] axe/Lighthouse: zero violations on all four routes.
- [ ] Manual pass completed with NVDA + Firefox and VoiceOver + Safari; results recorded.
- [ ] Keyboard-only run-through of all four routes and the settings workflow completed.
- [ ] 200% and 400% zoom, text-spacing, and forced-colors checks passed.
- [ ] Hostile-input test (HTML, long string, bidi/control characters) displays safely and doesn't break layout.
