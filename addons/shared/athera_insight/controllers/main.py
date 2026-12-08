import secrets
import time
from html import escape

from odoo import http
from odoo.http import request

from ..token import build_token, is_valid_key, is_valid_tenant

PAGE = """<!DOCTYPE html>
<html lang="id"><head><meta charset="utf-8"><meta name="referrer" content="no-referrer">
<title>Athera Insight</title></head>
<body style="font-family: system-ui, sans-serif; padding: 2rem">
<form id="sso" method="post" action="{action}">
<input type="hidden" name="token" value="{token}">
<p>Membuka Athera Insight…</p>
<button type="submit">Lanjutkan</button>
</form>
<script>document.getElementById("sso").submit();</script>
</body></html>"""


class AtheraInsight(http.Controller):
    @http.route("/athera_insight/open", type="http", auth="user", methods=["GET"])
    def open(self, **kwargs):
        user = request.env.user
        if not user.has_group("athera_insight.group_insight_user"):
            return request.make_response("Forbidden", status=403)
        params = request.env["ir.config_parameter"].sudo()
        url = (params.get_str("athera_insight.url") or "").rstrip("/")
        tenant = params.get_str("athera_insight.tenant") or ""
        key = (params.get_str("athera_insight.sso_key") or "").strip()
        if not url.startswith("https://") and not url.startswith("http://localhost"):
            url = ""
        if not (url and is_valid_tenant(tenant) and is_valid_key(key)):
            return request.make_response("Athera Insight is not configured for this database.", status=503)
        token = build_token(key, tenant, user.id, user.name, user.company_ids.ids, time.time(), secrets.token_hex(16))
        html = PAGE.format(action=escape(f"{url}/sso"), token=escape(token))
        return request.make_response(
            html,
            headers=[
                ("Content-Type", "text/html; charset=utf-8"),
                ("Cache-Control", "no-store"),
                ("Referrer-Policy", "no-referrer"),
            ],
        )
