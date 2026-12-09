from unittest.mock import patch

import requests

from odoo.tests import HttpCase, new_test_user, tagged

DATA = {
    "client": {"name": "PT Contoh <b>", "email": "", "phone": "", "address": "Jl. Satu\nJakarta", "vat": ""},
    "instance": {"slug": "contoh", "mode": "shared", "status": "active", "domains": ["contoh.example.com"]},
    "subscriptions": [
        {
            "name": "SUB/2026/0001",
            "state": "active",
            "start_date": "2026-12-01",
            "next_invoice_date": "2027-01-01",
            "currency": "IDR",
            "amount_total": 1500000.0,
            "lines": [
                {
                    "product": "Athera Insight",
                    "code": "ATH-INSIGHT",
                    "period": "monthly",
                    "quantity": 1.0,
                    "price_unit": 1500000.0,
                    "subtotal": 1500000.0,
                    "app_url": "https://insight.example.com",
                },
                {
                    "product": "Bad link",
                    "code": "",
                    "period": "monthly",
                    "quantity": 1.0,
                    "price_unit": 0.0,
                    "subtotal": 0.0,
                    "app_url": "javascript:alert(1)",
                },
            ],
        }
    ],
    "invoices": [
        {
            "name": "INV/2026/00001",
            "type": "out_invoice",
            "date": "2026-12-01",
            "due_date": "2026-12-15",
            "currency": "IDR",
            "amount_total": 1500000.0,
            "amount_residual": 0.0,
            "payment_state": "paid",
        }
    ],
}


class FakeResponse:
    def __init__(self, body):
        self.body = body

    def raise_for_status(self):
        pass

    def json(self):
        return self.body


@tagged("post_install", "-at_install")
class TestAccountPage(HttpCase):
    def setUp(self):
        super().setUp()
        self.env["ir.config_parameter"].sudo().set_str("athera_account.key", "client-key")
        new_test_user(self.env, login="boss", groups="base.group_user,base.group_system")
        new_test_user(self.env, login="plain", groups="base.group_user")

    def _open(self, body=None, error=None):
        with patch("odoo.addons.athera_account.controllers.main.requests.post") as post:
            post.side_effect = error
            post.return_value = FakeResponse(body)
            response = self.url_open("/athera_account")
        return response, post

    def test_admin_sees_account_from_erp(self):
        self.authenticate("boss", "boss")
        response, post = self._open({"jsonrpc": "2.0", "result": DATA})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        args, kwargs = post.call_args
        self.assertEqual(args[0], "https://erp.athera-digital.com/athera/account/v1")
        self.assertEqual(kwargs["headers"], {"X-Athera-Account-Key": "client-key"})
        html = response.text
        self.assertTrue(html.lstrip().startswith("<!DOCTYPE html>"))
        self.assertIn("PT Contoh &lt;b&gt;", html)
        self.assertIn("SUB/2026/0001", html)
        self.assertIn("Rp 1.500.000", html)
        self.assertIn('href="https://insight.example.com"', html)
        self.assertNotIn("javascript:", html)
        self.assertIn("INV/2026/00001", html)
        self.assertIn("Lunas", html)
        self.assertIn("contoh.example.com", html)

    def test_erp_refusal_or_outage_shows_message(self):
        self.authenticate("boss", "boss")
        response, _post = self._open({"jsonrpc": "2.0", "result": {"error": "forbidden"}})
        self.assertEqual(response.status_code, 200)
        self.assertIn("belum terhubung", response.text)
        response, _post = self._open(error=requests.ConnectionError("down"))
        self.assertIn("tidak dapat dihubungi", response.text)

    def test_non_admin_is_refused(self):
        self.authenticate("plain", "plain")
        response, post = self._open()
        self.assertEqual(response.status_code, 403)
        post.assert_not_called()

    def test_unconfigured_database_is_refused(self):
        self.env["ir.config_parameter"].sudo().set_str("athera_account.key", "")
        self.authenticate("boss", "boss")
        response, post = self._open()
        self.assertEqual(response.status_code, 503)
        post.assert_not_called()
