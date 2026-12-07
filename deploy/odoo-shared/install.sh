#!/usr/bin/env bash
# One-time (idempotent) VPS bootstrap of the odoo-shared runtime. Run from a checkout as root:
#   sudo deploy/odoo-shared/install.sh <image tag>
# Creates the Postgres role, odoo.conf with a generated admin_passwd, the data dir and the
# deploy allowlist entry, then starts the instance. Never prints secrets.
set -euo pipefail

tag=${1:?usage: install.sh <image tag>}
src=$(cd "$(dirname "$0")" && pwd)
dir=/srv/athera/odoo-saas/shared
creds=/home/athadmin/CREDENTIALS.md
odoo_uid=100   # user "odoo" in the official image

[[ $EUID -eq 0 ]] || { echo "run as root" >&2; exit 1; }
install -d -m 755 "$dir"
install -d -m 700 -o "$odoo_uid" "$dir/data"
install -d -m 700 "$dir/secrets"
install -m 644 "$src/compose.yaml" "$dir/compose.yaml"

athera-db-role odoo_shared
install -m 400 -o "$odoo_uid" /srv/athera/platform/postgres/roles/odoo_shared.password "$dir/secrets/db_password"

if [[ ! -f $dir/odoo.conf ]]; then
  pw=$(openssl rand -base64 32 | tr -d '/+=\n' | cut -c1-32)
  umask 077
  sed "s/__ADMIN_PASSWD__/$pw/" "$src/odoo.conf.example" >"$dir/odoo.conf"
  chown "$odoo_uid" "$dir/odoo.conf"
  # shellcheck disable=SC2016  # literal Markdown backticks
  printf -- '- odoo-shared admin_passwd (%s): `%s`\n' "$(date +%F)" "$pw" >>"$creds"
  echo "odoo.conf created (admin_passwd in $creds)"
fi

grep -q '^odoo-shared ' /srv/athera/deploy-allowlist || echo "odoo-shared $dir" >>/srv/athera/deploy-allowlist

# No secrets here; must be readable by `deploy` (athera-deploy runs compose as that user).
printf 'IMAGE_TAG=%s\n' "$tag" >"$dir/.env"   # so plain `docker compose ps|logs` work in $dir
chmod 644 "$dir/.env"

cd "$dir"
docker compose up -d
echo "odoo-shared up with tag $tag"
