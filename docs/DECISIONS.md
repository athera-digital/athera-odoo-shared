# Decisions

One line per decision. Claude reads this before asking questions and must not re-open these unless asked.
Platform-wide decisions live in athera-infra `docs/DECISIONS.md`.

| Date | Decision | Reason |
|---|---|---|
| 2026-12-07 | Stack: Odoo CE 20.0, base `odoo:20.0-20261203@sha256:d6055b1c…` (Docker Hub official image) | athera-infra DECISIONS B |
| 2026-12-07 | Hostname → DB: own server-wide module `athera_dbfilter` reading `X-Odoo-Dbfilter` (set per Traefik router), fullmatch, only with `proxy_mode`; instance `dbfilter = ^$` as fallback | OCA `dbfilter_from_header` has no 20.0 port (OCA/server-tools 20.0 tree, 2026-12-07); Odoo 20's native `X-Odoo-Database` header is stateless (`session.can_save = False` in `odoo/http/router.py`), so browsers can't log in with it; `%d`/`%h` can't map client-owned domains |
| 2026-12-07 | `athera_base`: login page without "Manage Databases"/database selector links, "Powered by Athera Digital Solution"; on install: main company country Indonesia, currency IDR (only if no journal items), admin tz Asia/Jakarta | Brief Phase 4 |
| 2026-12-07 | Image `ghcr.io/athera-digital/athera-odoo:20.0-<version>` (+ commit sha tag); addons at `/mnt/athera-addons`; dedicated images add `/mnt/extra-addons` | Brief Phase 4 |
| 2026-12-07 | Lint = ruff 0.17.6 (official `ghcr.io/astral-sh/ruff` image); tests = Odoo `--test-enable` in a throwaway `postgres:17.12` container (compose profile `local`) | Nothing installed on the host/CI runner |
| 2026-12-07 | odoo-shared sizing: workers 2, cron 1, `db_maxconn` 32, `limit_memory_soft/hard` 640/768 MiB, `limit_time_cpu/real` 600/1200 s, `mem_limit` 3g | athera-infra DECISIONS C |
| 2026-12-07 | odoo-shared has no Traefik labels (avoids Traefik's default router); routers are file-provider files in the proxy, services `odoo-shared` / `odoo-shared-ws` in athera-infra | One router per client host, each with its own DB header |
| 2026-12-08 | `athera_insight`: Odoo → Insight SSO with an HMAC-SHA256 token `ait1.<payload>.<sig>` (canonical JSON, base64url, 60 s, one-use jti) sent by an auto-submitting POST form; claims tenant, sub, name, cids (= user.company_ids), no login/email | efn ADR-041 pattern; token never in URLs/logs; Odoo needs no route from Insight |
| 2026-12-08 | SSO config per database in system parameters (`athera_insight.url/tenant/sso_key`); key = ASCII bytes of a >= 64-char hex string; access via group *Athera Insight User* (assigned by the client admin) | Shared instance = one DB per tenant; per-tenant keys |
| 2026-12-08 | Odoo 20 config parameters: `get_str`/`set_str` (and `get_bool/int/float`), `get_param`/`set_param` are gone | Found while testing `athera_insight` |
| 2026-12-08 | Rebrand across Athera products; Odoo gets the logo only (no clay theme). Assets come from athera-digital-website `public/brand/` + `src/app/` | Owner, see athera-digital-website DECISIONS |
| 2026-12-09 | Odoo branding in `athera_base`: default title "Athera", Athera favicon + apple-touch-icon, Athera logo on the login page only while the company uses Odoo's default logo; company logos and PWA manifest untouched | Clients keep their own logo; smallest change that removes Odoo's look |
| 2026-12-09 | `athera_gl_tb`: GL/TB as XLSX from a wizard + API via Odoo 20 JSON-2 public model methods (no custom controller); access = `account.group_account_readonly` or `account.group_account_manager`; posted only; P&L accounts reset per fiscal year, earlier result on the `equity_unaffected` account | Odoo CE has no GL/TB report; JSON-2 already gives API-key auth (bct demo Phase 2) |
| 2026-12-09 | `make test` uses two throwaway DBs: `test` (base, dbfilter, insight) and `test_gl_tb` (l10n_id + athera_gl_tb) | Installing `account` without a localisation loads the generic chart and changes the main company currency, which breaks `athera_base`'s IDR check |
