# Design System & Asset Registry (`DESIGN.md`)

> Single source of truth for visual tokens, UI primitives, document export layout, brand assets, propagation targets, and protected/approved files in `Assistente PA`.

## 1. Design Tokens & Redesign-Readiness
- **Single source of CSS tokens** (see `EXC-002` in `docs/EXCEPTIONS.md`): `:root` block of `modern-react/src/style.css` (`--bg`, `--paper`, `--ink`, `--teal`, `--teal-dark`, `--muted`, `--border`, `--soft`, `--warn`, `--danger`).
- **Typography:** `DM Sans` (body text) and `Bricolage Grotesque` (headings).
- **Shared stylesheets:** `modern-react/src/style.css`, `workspace.css`, `dashboard.css`, `tools.css`, `edit-pdf.css`.
- **Zero hardcoded visual values in `.tsx` components:** no hex colors (`#...`), `rgb()`/`rgba()`/`hsl()`, font names, `border-radius`, `box-shadow`, or fixed spacing in `.tsx` markup or inline `style={...}` (inline styles allowed only for runtime-computed values such as chart widths/positions, still referencing CSS tokens for colors/units).
- **Semantic tokens & progressive migration:** new tokens and classes must use semantic names (`--color-primary`, `--surface-card`, `--border-subtle`, `--text-muted`, `--radius-modal`), defined in `:root` as aliases of existing tokens (e.g., `--color-primary: var(--teal)`). Existing literal values in legacy CSS are migrated progressively when touching that area.
- **No generic global tag overrides or `!important`:** avoid broad tag selectors and cascade overrides that hinder a future full restyling.

## 2. Shared UI Primitives & Layout Rules
- **Mandatory reuse:** always reuse existing classes and primitives (`.btn` + `.primary`/`.light`/`.plain`/`.small`/`.danger`, `.squareBtn`, `.eyebrow`, `.docPanel`/`.previewPanel`/`.panelTitle`, `.docCard`, `.calBanner`, `.dialogBackdrop`/`.dialog`). Extract any pattern repeated across 2+ screens into a shared primitive.
- **Uniform modals** (visual reference: `modern-react/src/CalendarDownloadModal.tsx`):
  - Backdrop `.dialogBackdrop`; container `.dialog` with solid `var(--paper)` background (never transparent), column flex layout (`display:flex; flex-direction:column; max-height` + `overflow:hidden`).
  - Fixed header `.dialogTop`: uppercase `.eyebrow`, dark `h2` (`var(--ink)`), muted subtitle (`var(--muted)`), and `.squareBtn` `✕` with `aria-label`.
  - Single scrollable body (`flex:1; min-height:0; overflow-y:auto`) with `var(--border)` dividers, no overlapping text, no double vertical scrollbars.
  - Fixed footer `.dialogActions.calModalActions`: secondary `.btn.light` (`Chiudi`/`Annulla`) on the left, primary `.btn.primary` on the right.
  - Accessibility: `role="dialog"`, `aria-modal="true"`, `aria-labelledby`. Never use undefined wrappers (e.g., `.dialogCard`).
- **Unified feedback & banners:** use `.calBanner.ok`/`.error`, `.calBannerUnified` (`CalendarExportBanner.tsx`), and `DashboardAlert` with `role="status"`/`role="alert"`. No ad-hoc toast/banner styles.
- **Clean desktop layout:** prevent clipped text (`min-width:0`, `overflow-wrap:anywhere`; ellipsis only with `title` showing full text), avoid unexpected horizontal scroll, keep hierarchy `eyebrow → title → subtitle → content → actions`.
- **Document exports (PDF/DOCX):** always A4 portrait; centralize graphics, headers, and styles in shared layout modules (e.g., `engine/calendar_export_layout.py`) with dynamic layout and no text overlaps or empty blocks.

## 3. Asset Registry & Propagation Map

| Source Asset | Purpose | Generated / Linked Targets | Sync Script / Tool | Status |
| :--- | :--- | :--- | :--- | :--- |
| `modern-react/src/style.css` (`:root`) | Global CSS design tokens (colors, typography, states) | `modern-react/src/*.css`, all React UI screens/modals | Direct CSS import (`EXC-002`) | Active |
| `desktop/build/icon.svg` | Master application icon vector source | `desktop/build/icon.ico`, `desktop/build/icon_beta.ico`, `icon.png`, `icon_beta.png`, Electron build (`desktop/package.json`), Inno Setup (`installer.iss`) | `python desktop/build/generate_icon.py` (CI step 12 in `.github/workflows/release.yml`, `EXC-003`) | Active |
| `engine/assets/comune_salo_logo.png` | Official Comune di Salò coat of arms / logo | QR Code generator (`engine/qr_tools.py`), municipal document/report exports (`engine/calendar_export_layout.py`) | Bundled via PyInstaller `--add-data engine;engine` | Active |

## 4. Protected / Approved Assets
> Assets listed here **must not** be overwritten or regenerated without explicit user confirmation.

- `engine/assets/comune_salo_logo.png` — Official institutional logo of Comune di Salò.
- `desktop/build/icon.svg` — Approved master application icon source.
