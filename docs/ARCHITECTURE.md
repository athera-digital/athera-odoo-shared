# Architecture

## Overview
```
browser → Cloudflare → Traefik (router per client host, sets X-Odoo-Dbfilter: ^<client>_prod$)
        → odoo-shared (athera-odoo image, workers 2) → platform PostgreSQL (DB per client, role odoo_shared)
```
The `athera-odoo` image = official `odoo:20.0` + `addons/shared`. Clients with custom addons run their own
container `FROM athera-odoo` (Phase 6); clients without them get a DB on `odoo-shared`.

## Services
| Service | Tech | Port | Notes |
|---|---|---|---|
| odoo-shared | Odoo 20 | 8069 http, 8072 websocket (proxy network, alias `odoo-shared`) | no host port; routers in Traefik file provider |

## Hostname → database
`dbfilter = ^$` matches nothing; `athera_dbfilter` (server-wide) replaces it with the `X-Odoo-Dbfilter`
header when `proxy_mode` is on. Traefik's `headers.customRequestHeaders` overwrites any client-sent value,
so subdomains and client-owned domains both map to the DB named on their router.

## Data
Filestore `/srv/athera/odoo-saas/shared/data` (in restic backups); databases in the platform cluster (`pg_dump` nightly).

## Deploy
Local: `make dev` · Image: tag `v*` → GHCR `athera-odoo:20.0-<version>` → `athera-deploy odoo-shared <tag>`.
First install on the VPS: `sudo deploy/odoo-shared/install.sh <tag>`.
