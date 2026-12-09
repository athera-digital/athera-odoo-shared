import logging

import requests

from odoo import http
from odoo.http import request

_logger = logging.getLogger(__name__)

TIMEOUT = 10
STATES = {
    "active": "Aktif",
    "grace": "Masa tenggang",
    "suspended": "Ditangguhkan",
    "terminated": "Berakhir",
    "provisioning": "Disiapkan",
    "archived": "Diarsipkan",
}
PERIODS = {"monthly": "Bulanan", "quarterly": "Triwulanan", "yearly": "Tahunan", "once": "Sekali bayar"}
PAYMENT = {
    "not_paid": "Belum dibayar",
    "partial": "Dibayar sebagian",
    "in_payment": "Dalam proses",
    "paid": "Lunas",
    "reversed": "Dibatalkan",
}


def money(amount, currency):
    text = f"{amount:,.0f}".replace(",", ".")
    return f"Rp {text}" if currency == "IDR" else f"{currency} {text}"


def fetch_account(url, key):
    """POST to Athera ERP's client account API; returns (data, error)."""
    try:
        response = requests.post(
            f"{url}/athera/account/v1",
            json={"jsonrpc": "2.0", "method": "call", "params": {}},
            headers={"X-Athera-Account-Key": key},
            timeout=TIMEOUT,
        )
        response.raise_for_status()
        body = response.json()
    except (requests.RequestException, ValueError) as exc:
        _logger.warning("Athera ERP account API call failed: %s", exc)
        return None, "Athera ERP tidak dapat dihubungi. Coba lagi nanti."
    result = body.get("result") if isinstance(body, dict) else None
    if not isinstance(result, dict) or "error" in result:
        _logger.warning("Athera ERP account API refused: %s", body)
        return None, "Akun ini belum terhubung ke Athera ERP. Hubungi Athera."
    return result, None


class AtheraAccount(http.Controller):
    @http.route("/athera_account", type="http", auth="user", methods=["GET"])
    def page(self, **kwargs):
        if not request.env.user.has_group("base.group_system"):
            return request.make_response("Forbidden", status=403)
        params = request.env["ir.config_parameter"].sudo()
        url = (params.get_str("athera_account.erp_url") or "").rstrip("/")
        key = (params.get_str("athera_account.key") or "").strip()
        if not url.startswith("https://") and not url.startswith("http://localhost"):
            url = ""
        if not (url and key):
            return request.make_response("Akun Athera is not configured for this database.", status=503)
        data, error = fetch_account(url, key)
        response = request.render(
            "athera_account.account_page",
            {"data": data, "error": error, "money": money, "states": STATES, "periods": PERIODS, "payment": PAYMENT},
        )
        response.headers["Cache-Control"] = "no-store"
        return response
