# athera_chatter_bottom — SPEC

On XXL screens (≥ 1534 px) Odoo Community 20 shows the chatter in a column to the right of every form (`mail` `FormRenderer.mailLayout()` → `SIDE_CHATTER`), so the form itself gets only part of the screen. This module always puts the chatter below the form, in every app. Owner request 2026-12-22 (DECISIONS).

## Behaviour
- `mailLayout()` is patched: `SIDE_CHATTER` → `BOTTOM_CHATTER`, `EXTERNAL_COMBO_XXL` → `EXTERNAL_COMBO`. Smaller screens already use the bottom layouts; `COMBO` (attachment preview on the side, e.g. vendor bills, chatter below) is unchanged.
- SCSS: on XXL web lays the form renderer out as a row (sheet | chatter) with separate scroll areas. When the chatter is below (`.o-mail-Form-chatter:not(.o-aside)`), the renderer becomes a column, the page scrolls as on smaller screens, and the sheet drops web's 1400 px max-width so the form uses the full width.
- No settings, no data, no Python models: install to enable, uninstall to go back. Depends on `mail` only.

## Checks
- Tests: the patch and the SCSS are in `web.assets_backend` after mail's `form_renderer.js`; the backend CSS bundle compiles with the module's rules.
- Browser (Playwright, local, 2026-12-22): contact form at 2560 / 1920 / 1280 px — without the module the chatter is aside at 2560 / 1920; with it the sheet is 2560 / 1920 / 1280 wide and the chatter sits below it; a long product form scrolls to the chatter; no page errors.
