# athera-odoo-shared

The `athera-odoo` base image (FROM odoo:20.0), the shared addons for all clients, and the `odoo-shared` multi-client instance.

## Stack
Odoo Community 20.0 (`odoo:20.0-20261203`, digest-pinned in `Dockerfile`) · Python 3.12 · PostgreSQL 17 (platform cluster; local tests use a throwaway container) · ruff 0.17.6.

## Commands (the only ones you need)
| Task | Command |
|---|---|
| First setup | `make setup` |
| Run locally | `make dev` |
| Lint / format | `make lint` |
| Tests | `make test` |
| Build images | `make build` |
| Start / stop stack | `make up` / `make down` |

## Folder map
- `addons/shared/` — shared addons baked into the image at `/mnt/athera-addons` (`athera_base`, `athera_dbfilter`, `athera_insight`, `athera_gl_tb`, `athera_account`, `athera_analytics`, `athera_l10n_id_reports`, `athera_bank_statement_import`, `athera_bank_reconcile`, `athera_l10n_id_pph_final`, `athera_fnb`, `athera_retail`, `athera_3pl`, `athera_laundry`, `athera_accounting`, `athera_finance`, `athera_finance_accounting`, `athera_finance_reports`, `athera_accounting_reports`, `athera_account_followup`, `athera_asset`, `athera_account_deferred`, `athera_budget`, `athera_approvals` (+ glues `athera_approvals_purchase`, `_account`, `_hr`), `athera_helpdesk`, `athera_stock_barcode`, `athera_sale_recurring`, `athera_rental` (+ glues `athera_rental_fleet`, `athera_rental_recurring`), `athera_payroll` (+ `athera_l10n_id_payroll`, glues `athera_payroll_holidays`, `_attendance`), `athera_hotel` (+ glue `athera_hotel_pos`), `athera_plantation` (+ glue `athera_plantation_payroll`), `athera_consolidation`, `athera_chatter_bottom`); module SPEC/REFERENCES in `docs/modules/<module>/`
- `Dockerfile`, `odoo.conf` — the `ghcr.io/athera-digital/athera-odoo` image and its default config
- `compose.yaml` — local dev/tests only (profile `local`)
- `deploy/odoo-shared/` — runtime compose, `odoo.conf.example`, one-time `install.sh` for the VPS
- `docs/` — PROGRESS, DECISIONS, ARCHITECTURE
- `.github/workflows/` — ci.yml, deploy.yml

## Project-specific rules
- Athera platform rules: `~/work/athera/CLAUDE.md` and `athera-infra/docs/DECISIONS.md` (one shared Postgres, no per-project DB service, Odoo 20 only).
- Deploy = `deploy.yml` → forced command `athera-deploy <app> <tag>` on the VPS; set repo variable `APP` to enable.
- Image tags: `v1.2.3` → `athera-odoo:20.0-1.2.3`. Every shared addon has tests; `make test` runs them.
- `athera_dbfilter` must stay a server-wide module; every Traefik router for an instance must set `X-Odoo-Dbfilter`.

## Environments
- Local: docker compose · Staging: `staging` branch → VPS staging · Production: tag `v*` → VPS prod (manual approval)
