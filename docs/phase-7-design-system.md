# Skillion design system

Skillion uses graphite and blue-black surfaces in dark mode, neutral white and soft green surfaces in light mode, and electric lime for emphasis. Space Grotesk sets the display typography. Inter supports dense study and analytics screens. The rounded-square mark, cutout glyph and restrained orbit illustration identify the platform on the landing and sign-in pages.

## Theme tokens

| Purpose | Dark | Light | Source |
| --- | --- | --- | --- |
| Main background | `#0B0F19` | `#F3F5F0` | `--bg` |
| Navigation | `#101522` | `#FBFCF9` | `--nav` |
| Card | `#151C2C` | `#FFFFFF` | `--panel` |
| Raised control | `#1B2435` | `#E9EDE5` | `--raised` |
| Main text | `#F4F6FA` | `#142019` | `--ink` |
| Supporting text | `#AFB9CB` | `#43534B` | `--muted` |
| Accent text | `#C5FF35` | `#496B12` | `--accent` |
| Primary action | `#C5FF35` | `#C5FF35` | `--action` and dark `--on-accent` |
| Focus indication | `#D8FF78` | `#4C6F10` | `--focus` |

Other tokens cover subtle borders and stronger input boundaries, semantic success, alert, danger and informational surfaces, charts, typography, shadows and control radius. Base spacing steps use `--s1` through `--s10`. The compact sidebar is 76 px and expands to 236 px. Button press feedback uses a 150 ms transition. Theme colours update together to preserve contrast while switching. Use tokens for new UI surfaces and compare both theme states. [Theme source](../frontend/src/theme.css)

First visits open in Dark. **Appearance** supports Dark, Light and System, and stores the choice in `localStorage` under `skillion.theme`. That preference carries no account data. The same-origin script in the document head chooses the palette before the UI mounts. System follows the operating-system preference. Screen print rules use a light page with report content and hide navigation.

Inter and Space Grotesk use locally served Latin variable-font files under SIL OFL. System fallbacks handle characters outside the font subset. [Inter license](../frontend/public/fonts/Inter-OFL.txt) · [Space Grotesk license](../frontend/public/fonts/Space-Grotesk-OFL.txt)

## Controls and composition

| Pattern | Implementation |
| --- | --- |
| Buttons and links | Shared primary and secondary controls. Icon-only buttons receive accessible names. Text links name the destination. |
| Inputs and filters | Native labeled inputs and selects, shared account field wrapper, focus outline, inline errors and linked hints. |
| Segmented filters | `FilterTabs` renders a labeled group of pressed buttons for a single content filter. Assessment radio choices use native inputs where appropriate. |
| Cards and sections | Shared `panel` surface, `MetricCard` for metrics, compact eyebrow labels and real comparison context. Full-page positioning is owned by each feature. |
| Navigation and breadcrumbs | Role-specific sidebar, current-page markup, compact desktop rail, mobile native dialog, focus on the active destination and a skip link. |
| Dialogs and popovers | Use native modal dialogs for confirmation and an Escape-aware popover for appearance and account actions. Restore keyboard focus on close. |
| Progress and readiness | Labeled native progress where applicable. The score ring labels the value and scale. Insufficient evidence uses a separate text state. |
| Tables and pagination | Retain native table semantics. Give wide report tables locally controlled scrolling. Prev/Next and counts describe the current set. |
| Status, loading and errors | Shared loading card with a static skeleton, informative empty states, inline errors with retry, and non-blocking success announcements. Keep a field-specific message next to its control. |
| Chart containers | Shared axis, series, tooltip and cursor colours. Numeric score plots retain 0–100. Keyboard and text/tabular views expose values. Historical series stay grouped by role and policy. |

The product grid uses 12 columns on larger screens. At 900 px the desktop sidebar yields to the drawer. Workspace grid, forms and visualization panels stack as space narrows. Public features and hero elements reflow separately around 900, 680 and 460 px. CSS breakpoint rules live alongside the relevant composition. Shared chart wrappers clip drawing to their current container during resize. [Components](../frontend/src/components/ui) · [Shell styles](../frontend/src/styles.css) · [Product compositions](../frontend/src/product.css)

## Status and evidence language

Use a text label or icon with every semantic state. Lime marks actionable or selected UI and emphasizes chosen data. Use success for verified completion, amber for warnings, rose for errors and blue for informational states. A read-only chart bar may represent observed performance, a target line or a simulated cutoff, so its label should name that quantity. Clearly identify self-reported completion, verified activity, missing evidence and suppression. The role readiness ring renders when the API supplies a numeric index. A measured result of zero can still be displayed.

Keep pages and dialogs navigable by keyboard. Preserve focus rings, form descriptions, heading order and screen-reader status changes. A graphic without equivalent written data should have an accessible name or an adjacent data table. Reduced-motion mode switches off cosmetic motion. The timed workspace uses static surfaces. [Verification and remaining accessibility work](phase-7-release.md) · [WCAG 2.2](https://www.w3.org/TR/WCAG22/)
