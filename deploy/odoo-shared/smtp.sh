#!/usr/bin/env bash
# Sets outgoing mail for every odoo-shared database (password reset, invoices, ...): odoo.conf smtp_* keys,
# sending as noreply@ via mail.athera-digital.com:587 STARTTLS (athera-infra DECISIONS 2026-12-07).
# Idempotent. Run as root; asks for the noreply@ mailbox password (later noreply@ line in ~/CREDENTIALS.md):
#   sudo deploy/odoo-shared/smtp.sh
# Never prints the password. Restarts the odoo container to load the config.
set -euo pipefail

dir=/srv/athera/odoo-saas/shared
conf=$dir/odoo.conf
from=noreply@athera-digital.com

[[ $EUID -eq 0 ]] || { echo "run as root" >&2; exit 1; }
[[ -f $conf ]] || { echo "$conf missing: run install.sh first" >&2; exit 1; }

read -rsp "Password for $from: " pw; echo
[[ -n $pw ]] || { echo "empty password" >&2; exit 1; }

umask 077
tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
grep -vE '^(smtp_server|smtp_port|smtp_ssl|smtp_user|smtp_password|email_from|from_filter)[[:space:]]*=' "$conf" >"$tmp"
printf '%s\n' \
  "smtp_server = mail.athera-digital.com" \
  "smtp_port = 587" \
  "smtp_ssl = True" \
  "smtp_user = $from" \
  "smtp_password = $pw" \
  "email_from = $from" \
  "from_filter = $from" >>"$tmp"
cat "$tmp" >"$conf"   # in place: keeps owner/mode and the inode the container bind-mounts
echo "smtp keys set in $conf"

cd "$dir"
docker compose restart odoo
