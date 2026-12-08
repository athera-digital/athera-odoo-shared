# Progress

## Current
**Done:**
- 2026-12-08 `athera_insight` (SSO to Athera Insight): group *Athera Insight User*, menu *Insight* → `/athera_insight/open` → auto-POST form with an `ait1` HMAC token (60 s, jti, tenant, uid, name, allowed company ids). Config per DB: system parameters `athera_insight.url` (default https://insight.athera-digital.com), `athera_insight.tenant`, `athera_insight.sso_key`. Checks: `make lint`; `make test` 0 failed / 0 errors, 5 athera_insight tests (fixed vector shared with athera-insight, group 403, unconfigured 503, token claims); e2e local Odoo 20 → Insight web: login, token, cookie, dashboards, replay refused.

**In progress:**
- 

**Next:**
1. Release `v0.2.0` (image with `athera_insight`) and roll it to Athera ERP / odoo-shared; per DB: install `athera_insight`, set `athera_insight.tenant` + `athera_insight.sso_key` (same key as Insight `INSIGHT_SSO_KEY_<SLUG>`), add users to the group.

**Blockers / questions:**
- 

## History (last 3 sessions)
