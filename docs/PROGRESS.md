# Progress

## Current
**Done:**
- 2026-12-12 `athera_analytics` 20.0.1.0.0 (bct Phase 7, code): groups *Athera Analytics User* / *Admin*, menu *Analytics* → `/athera_analytics/open` → auto-POST `ait1` token (tenant, sub, login, name, cids, role) to `<athera_analytics.url>/sso`; `POST /athera_analytics/api` for Analytics with signed request tokens: `verify` (login + password → identity, 401/403 `no_access`/`mfa`) and `trial_balance` / `general_ledger` run as the user. Config per DB: `athera_analytics.url` (default https://analytics.athera-digital.com), `.tenant`, `.sso_key`. Checks: `make lint` all passed; `make test` DB `test` 0 failed / 0 errors of 20, DB `test_gl_tb` (+ athera_analytics) 0 failed / 0 errors of 21 (12 new: fixed vectors shared with Analytics, refusals, menu token + role, verify, TB/GL as user, Odoo access refusal). Not released yet.

- 2026-12-09 `v0.5.0` deployed (run 48256405021, owner approved): `odoo-shared-odoo-1` healthy on `athera-odoo:20.0-0.5.0`; `-i athera_account` on `bct_prod` → 20.0.1.0.0; key set by athera-erp `deploy/erp/account-key.sh bct`. E2E (2026-12-09): `odoo shell` in `bct_prod` calls `fetch_account` with the stored key → https://erp.athera-digital.com returns PT BCT, instance bct, `SUB/2026/0003` active with ATH-ERP/INSIGHT/ANALYTICS at 0 (Insight link https://insight.athera-digital.com), 0 posted invoices; page template renders (contract, `Rp 0`, Insight link); wrong key → "belum terhubung"; menu group = Administrator only; anonymous `GET /athera_account` → 303 login.

- 2026-12-08 `athera_insight` (SSO to Athera Insight): group *Athera Insight User*, menu *Insight* → `/athera_insight/open` → auto-POST form with an `ait1` HMAC token (60 s, jti, tenant, uid, name, allowed company ids). Config per DB: system parameters `athera_insight.url` (default https://insight.athera-digital.com), `athera_insight.tenant`, `athera_insight.sso_key`. Checks: `make lint`; `make test` 0 failed / 0 errors, 5 athera_insight tests (fixed vector shared with athera-insight, group 403, unconfigured 503, token claims); e2e local Odoo 20 → Insight web: login, token, cookie, dashboards, replay refused.

- 2026-12-09 Brand (Odoo logo only): `athera_base` 20.0.1.1.0 — title "Athera" (was "Odoo"), Athera favicon + apple-touch-icon, Athera logo on the login page while the company still has Odoo's default logo (an uploaded company logo wins); assets copied from athera-digital-website. Checks: `make lint` all passed; `make test` 0 failed / 0 errors of 16 (new `test_login_page_uses_athera_brand`, `test_brand_assets_are_served`).

- 2026-12-09 `athera_gl_tb` 20.0.1.0.0 (bct demo Phase 2): menu Accounting → Reporting → *Buku Besar & Neraca Saldo* (wizard: period, company) → XLSX downloads; API = public methods `athera.gl.tb.report.trial_balance` / `general_ledger` over JSON-2 (`POST /json/2/athera.gl.tb.report/<method>`, API-key bearer). Posted entries only; income/expense reset per fiscal year, earlier-year result shown on the current year earnings account. Checks: `make lint` all passed; `make test` DB `test` 0 failed / 0 errors of 16, DB `test_gl_tb` (l10n_id + athera_gl_tb) 0 failed / 0 errors of 9 (TB debit = credit, row values, GL running balance, bad period, access refused, XLSX, JSON-2 call).

- 2026-12-09 `v0.4.0` deployed (run 48222825325; 1st attempt SSH timeout from runner, rerun OK after owner approval): `odoo-shared-odoo-1` healthy on `athera-odoo:20.0-0.4.0` (`sha256:0e8faffb…da875d9` = pushed digest); bct + demo login 200. `-i athera_gl_tb` on `bct_prod` → installed 20.0.1.0.0; odoo shell as admin: menu present, TB 2026 IDR balanced (0 rows, 0 posted lines yet), XLSX starts with `PK`.

- 2026-12-09 `athera_account` 20.0.1.0.0 (bct Phase 5, code): menu *Akun Athera* (group Settings / `base.group_system` only) → `/athera_account` page: profile, subscriptions + app links (https only), instance, invoices, read server-side from Athera ERP `POST <athera_account.erp_url>/athera/account/v1` with header `X-Athera-Account-Key` (system parameter `athera_account.key`, set per DB; default URL https://erp.athera-digital.com). ERP refusal/outage → message on the page; unconfigured → 503. Checks: `make lint` all passed; `make test` DB `test` 0 failed / 0 errors of 20 (+4 athera_account: rendered data + escaping + bad link dropped, refusal/outage message, non-admin 403, unconfigured 503), DB `test_gl_tb` 0 failed / 0 errors of 9. Not released yet.

**In progress:**
- 

**Next:**
1. — (no open step; new client DB on odoo-shared: run insight `odoo-sso.sh`, `-i athera_gl_tb` if it uses accounting)

**Blockers / questions:**
- 

## History (last 3 sessions)
- 2026-12-09 `athera_insight` rollout verified in production: installed 20.0.1.0.0 + configured in `athera_erp` (tenant `athera`) and `demo_prod` (tenant `demo`) since 2026-12-08 (insight `odoo-sso.sh`); SSO key hash = Insight `INSIGHT_SSO_KEY_<SLUG>` for both; 1 user in the group per DB. E2E: token built in `odoo shell` per DB → `POST https://insight.athera-digital.com/sso` → 303 `/sales` + `insight_session` cookie, `/sales` `/receivables` `/pnl` render dashboards, replay → `/login?error=sso`.
- 2026-12-09 athera-erp `v0.2.2` (base `20.0-0.3.0`) deployed, `-u athera_base` on `athera_erp` → 20.0.1.1.0, erp login shows Athera title/logo/favicon. Brand thread done.
- 2026-12-09 `v0.3.0` released: deploy run 48198428154 success, `odoo-shared-odoo-1` healthy on `athera-odoo:20.0-0.3.0` (`sha256:5f66c773…40f6b` = pushed digest). `-u athera_base` on `demo_prod` (the only DB on odoo-shared) → `latest_version` 20.0.1.1.0; `https://demo.athera-digital.com/web/login` → `<title>Athera</title>`, Athera logo + favicon served (200). (`v0.2.0` had already been deployed 2026-12-08.)
