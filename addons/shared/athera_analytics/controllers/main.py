import json
import logging
import secrets
import time
from html import escape

from odoo import http
from odoo.exceptions import AccessDenied, AccessError, UserError
from odoo.http import request

from ..token import TokenError, is_valid_key, is_valid_tenant, sign, verify

_logger = logging.getLogger(__name__)

SSO_AUD = "athera-analytics"
REQUEST_AUD = "odoo"
REQUEST_ISS = "athera-analytics"
USER_GROUP = "athera_analytics.group_analytics_user"
ADMIN_GROUP = "athera_analytics.group_analytics_admin"
GL_TB_OPS = ("trial_balance", "general_ledger")

PAGE = """<!DOCTYPE html>
<html lang="id"><head><meta charset="utf-8"><meta name="referrer" content="no-referrer">
<title>Athera Analytics</title></head>
<body style="font-family: system-ui, sans-serif; padding: 2rem">
<form id="sso" method="post" action="{action}">
<input type="hidden" name="token" value="{token}">
<p>Membuka Athera Analytics…</p>
<button type="submit">Lanjutkan</button>
</form>
<script>document.getElementById("sso").submit();</script>
</body></html>"""


def _config():
    params = request.env["ir.config_parameter"].sudo()
    url = (params.get_str("athera_analytics.url") or "").rstrip("/")
    if not url.startswith("https://") and not url.startswith("http://localhost"):
        url = ""
    tenant = params.get_str("athera_analytics.tenant") or ""
    key = (params.get_str("athera_analytics.sso_key") or "").strip()
    return url, tenant, key


def identity(user):
    """What Analytics learns about an Odoo user: no password, no email beyond the login."""
    return {
        "sub": user.id,
        "login": user.login,
        "name": " ".join(str(user.name or "").split())[:64],
        "cids": sorted(user.company_ids.ids),
        "role": "admin" if user.has_group(ADMIN_GROUP) else "staff",
    }


def _json(status, body):
    return request.make_response(
        json.dumps(body, default=str),
        status=status,
        headers=[("Content-Type", "application/json"), ("Cache-Control", "no-store")],
    )


class AtheraAnalytics(http.Controller):
    @http.route("/athera_analytics/open", type="http", auth="user", methods=["GET"])
    def open(self, **kwargs):
        user = request.env.user
        if not user.has_group(USER_GROUP):
            return request.make_response("Forbidden", status=403)
        url, tenant, key = _config()
        if not (url and is_valid_tenant(tenant) and is_valid_key(key)):
            return request.make_response("Athera Analytics is not configured for this database.", status=503)
        token = sign(key, SSO_AUD, "odoo", tenant, identity(user), time.time(), secrets.token_hex(16))
        html = PAGE.format(action=escape(f"{url}/sso"), token=escape(token))
        return request.make_response(
            html,
            headers=[
                ("Content-Type", "text/html; charset=utf-8"),
                ("Cache-Control", "no-store"),
                ("Referrer-Policy", "no-referrer"),
            ],
        )

    @http.route("/athera_analytics/api", type="http", auth="public", methods=["POST"], csrf=False, save_session=False)
    def api(self, **kwargs):
        """Server-to-server calls from Athera Analytics: body {"token": <request token>}.

        op "verify": args {login, password} -> identity (password checked by Odoo, incl. its login cooldown).
        op "trial_balance" / "general_ledger": args {sub, date_from, date_to, company_id?} -> athera_gl_tb data,
        run as that user (Odoo access rules and company access apply).
        """
        _url, tenant, key = _config()
        if not (is_valid_tenant(tenant) and is_valid_key(key)):
            return _json(503, {"error": "not_configured"})
        try:
            token = json.loads(request.httprequest.get_data(as_text=True) or "{}").get("token")
            claims = verify(key, token, REQUEST_AUD, REQUEST_ISS, tenant, time.time())
        except (TokenError, ValueError, AttributeError):
            return _json(401, {"error": "bad_token"})
        op, args = claims.get("op"), claims.get("args")
        if not isinstance(args, dict):
            return _json(400, {"error": "bad_request"})
        if op == "verify":
            return self._verify(args)
        if op in GL_TB_OPS:
            return self._gl_tb(op, args)
        return _json(400, {"error": "bad_request"})

    def _verify(self, args):
        login, password = args.get("login"), args.get("password")
        if not (isinstance(login, str) and isinstance(password, str) and login and password):
            return _json(400, {"error": "bad_request"})
        users = request.env["res.users"].sudo()
        credential = {"type": "password", "login": login, "password": password}
        try:
            uid = users.authenticate(credential, {"interactive": True})["uid"]
        except AccessDenied:
            return _json(401, {"error": "invalid_credentials"})
        user = users.browse(uid)
        if user._mfa_type():
            return _json(403, {"error": "mfa"})
        if not user.has_group(USER_GROUP):
            return _json(403, {"error": "no_access"})
        return _json(200, identity(user))

    def _gl_tb(self, op, args):
        if "athera.gl.tb.report" not in request.env:
            return _json(404, {"error": "gl_tb_not_installed"})
        sub = args.get("sub")
        user = request.env["res.users"].sudo().browse(sub if isinstance(sub, int) else 0).exists()
        if not (user and user.active and user.has_group(USER_GROUP)):
            return _json(403, {"error": "no_access"})
        company_id = args.get("company_id")
        if company_id is not None and not isinstance(company_id, int):
            return _json(400, {"error": "bad_request"})
        report = request.env(user=user.id)["athera.gl.tb.report"]
        try:
            data = getattr(report, op)(args.get("date_from"), args.get("date_to"), company_id=company_id)
        except AccessError:
            return _json(403, {"error": "no_access"})
        except (UserError, ValueError, TypeError) as exc:
            _logger.info("athera_analytics %s refused: %s", op, exc)
            return _json(400, {"error": "bad_request"})
        return _json(200, data)
