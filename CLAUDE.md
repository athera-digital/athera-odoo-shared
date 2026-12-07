# athera-odoo-shared

The `athera-odoo` base image (FROM odoo:20.0), the shared addons for all clients, and the `odoo-shared` multi-client instance.

## Stack
Odoo Community 20 — list exact versions here (runtime, framework, DB).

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
- `apps/` or `src/` — application code
- `infra/` — deploy scripts, Ansible, nginx/traefik config
- `docs/` — PROGRESS, DECISIONS, ARCHITECTURE
- `.github/workflows/` — ci.yml, deploy.yml

## Project-specific rules
- Athera platform rules: `~/work/athera/CLAUDE.md` and `athera-infra/docs/DECISIONS.md` (one shared Postgres, no per-project DB service, Odoo 20 only).
- Deploy = `deploy.yml` → forced command `athera-deploy <app> <tag>` on the VPS; set repo variable `APP` to enable.

## Environments
- Local: docker compose · Staging: `staging` branch → VPS staging · Production: tag `v*` → VPS prod (manual approval)
