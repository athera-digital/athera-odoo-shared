# Progress

## Current
**Done:**
- 2026-12-08 `athera_insight` (SSO to Athera Insight): group *Athera Insight User*, menu *Insight* → `/athera_insight/open` → auto-POST form with an `ait1` HMAC token (60 s, jti, tenant, uid, name, allowed company ids). Config per DB: system parameters `athera_insight.url` (default https://insight.athera-digital.com), `athera_insight.tenant`, `athera_insight.sso_key`. Checks: `make lint`; `make test` 0 failed / 0 errors, 5 athera_insight tests (fixed vector shared with athera-insight, group 403, unconfigured 503, token claims); e2e local Odoo 20 → Insight web: login, token, cookie, dashboards, replay refused.

- 2026-12-09 Brand (Odoo logo only): `athera_base` 20.0.1.1.0 — title "Athera" (was "Odoo"), Athera favicon + apple-touch-icon, Athera logo on the login page while the company still has Odoo's default logo (an uploaded company logo wins); assets copied from athera-digital-website. Checks: `make lint` all passed; `make test` 0 failed / 0 errors of 16 (new `test_login_page_uses_athera_brand`, `test_brand_assets_are_served`).

**In progress:**
- 

**Next:**
1. Roll `athera_insight` out per DB: install it, set `athera_insight.tenant` + `athera_insight.sso_key` (same key as Insight `INSIGHT_SSO_KEY_<SLUG>`), add users to the group.

**Blockers / questions:**
- 

## History (last 3 sessions)
- 2026-12-09 athera-erp `v0.2.2` (base `20.0-0.3.0`) deployed, `-u athera_base` on `athera_erp` → 20.0.1.1.0, erp login shows Athera title/logo/favicon. Brand thread done.
- 2026-12-09 `v0.3.0` released: deploy run 48198428154 success, `odoo-shared-odoo-1` healthy on `athera-odoo:20.0-0.3.0` (`sha256:5f66c773…40f6b` = pushed digest). `-u athera_base` on `demo_prod` (the only DB on odoo-shared) → `latest_version` 20.0.1.1.0; `https://demo.athera-digital.com/web/login` → `<title>Athera</title>`, Athera logo + favicon served (200). (`v0.2.0` had already been deployed 2026-12-08.)
