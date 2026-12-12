import json
import re
import secrets
import time
from html import unescape

from odoo.tests import BaseCase, HttpCase, new_test_user, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon

from ..token import TokenError, sign, verify

KEY = "0123456789abcdef" * 4
# Same vectors as athera-analytics apps/api/tests/test_odoo_token.py: change both or neither.
SSO_VECTOR = (
    "ait1.eyJhdWQiOiJhdGhlcmEtYW5hbHl0aWNzIiwiY2lkcyI6WzEsMl0sImV4cCI6MTc2NTAwMDA2MCwiaWF0IjoxNzY1MDAwMDAwLCJpc3Mi"
    "OiJvZG9vIiwianRpIjoiMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAiLCJsb2dpbiI6ImJ1ZGlAZXhhbXBsZS5jb20iLCJuYW1l"
    "IjoiQnVkaSBTYW50b3NvXHUwMGU5Iiwicm9sZSI6ImFkbWluIiwic3ViIjo3LCJ0ZW5hbnQiOiJiY3QiLCJ2IjoxfQ"
    ".oo58PbqgWOSscIB9gc1pbXbai4Pc-lZgRfaXlLeuSws"
)
REQUEST_VECTOR = (
    "ait1.eyJhcmdzIjp7ImxvZ2luIjoiYnVkaUBleGFtcGxlLmNvbSIsInBhc3N3b3JkIjoicmFoYXNpYSJ9LCJhdWQiOiJvZG9vIiwiZXhwIjo"
    "xNzY1MDAwMDYwLCJpYXQiOjE3NjUwMDAwMDAsImlzcyI6ImF0aGVyYS1hbmFseXRpY3MiLCJqdGkiOiIxMTExMTExMTExMTExMTExMTExMTE"
    "xMTExMTExMTExMSIsIm9wIjoidmVyaWZ5IiwidGVuYW50IjoiYmN0IiwidiI6MX0.PynrWKmTiYV-y2MEf7BDIBG61OG3ol0I4Yu4j5Iyncg"
)
NOW = 1765000000


@tagged("post_install", "-at_install")
class TestToken(BaseCase):
    def test_fixed_vectors(self):
        sso = sign(
            KEY,
            "athera-analytics",
            "odoo",
            "bct",
            {"sub": 7, "login": "budi@example.com", "name": "Budi Santosoé", "cids": [1, 2], "role": "admin"},
            NOW,
            "0" * 32,
        )
        self.assertEqual(sso, SSO_VECTOR)
        args = {"login": "budi@example.com", "password": "rahasia"}
        req = sign(KEY, "odoo", "athera-analytics", "bct", {"op": "verify", "args": args}, NOW, "1" * 32)
        self.assertEqual(req, REQUEST_VECTOR)

    def test_verify_round_trip_and_refusals(self):
        claims = verify(KEY, REQUEST_VECTOR, "odoo", "athera-analytics", "bct", NOW + 10)
        self.assertEqual((claims["op"], claims["args"]["login"]), ("verify", "budi@example.com"))
        prefix, body, sig = REQUEST_VECTOR.split(".")
        bad = [
            (KEY, REQUEST_VECTOR, "odoo", "bct", NOW + 61 + 30),  # expired
            (KEY, REQUEST_VECTOR, "athera-analytics", "bct", NOW),  # wrong audience
            (KEY, REQUEST_VECTOR, "odoo", "demo", NOW),  # other tenant
            ("f" * 64, REQUEST_VECTOR, "odoo", "bct", NOW),  # other key
            (KEY, f"{prefix}.{body}x.{sig}", "odoo", "bct", NOW),  # tampered
            (KEY, "not-a-token", "odoo", "bct", NOW),
        ]
        for key, token, aud, tenant, now in bad:
            with self.assertRaises(TokenError):
                verify(key, token, aud, "athera-analytics", tenant, now)


def _decode_sso(token):
    return verify(KEY, token, "athera-analytics", "odoo", "bct", time.time())


@tagged("post_install", "-at_install")
class TestApi(AccountTestInvoicingCommon, HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        params = cls.env["ir.config_parameter"].sudo()
        params.set_str("athera_analytics.tenant", "bct")
        params.set_str("athera_analytics.sso_key", KEY)
        cls.staff = new_test_user(
            cls.env,
            login="staff@example.com",
            password="staff-pass-123",
            groups="base.group_user,athera_analytics.group_analytics_user,account.group_account_readonly",
            company_ids=[(6, 0, cls.env.company.ids)],
        )
        cls.admin = new_test_user(
            cls.env,
            login="aadmin",
            password="admin-pass-123",
            groups="base.group_user,athera_analytics.group_analytics_admin",
        )
        cls.plain = new_test_user(cls.env, login="plain", password="plain-pass-123", groups="base.group_user")

    def _call(self, op, args, key=KEY):
        claims = {"op": op, "args": args}
        token = sign(key, "odoo", "athera-analytics", "bct", claims, time.time(), secrets.token_hex(16))
        response = self.url_open(
            "/athera_analytics/api", data=json.dumps({"token": token}), headers={"Content-Type": "application/json"}
        )
        return response.status_code, response.json()

    # --- menu SSO ---------------------------------------------------------------------------
    def test_open_gives_auto_post_form_with_identity(self):
        self.authenticate("staff@example.com", "staff-pass-123")
        response = self.url_open("/athera_analytics/open")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertIn('action="https://analytics.athera-digital.com/sso"', response.text)
        token = unescape(re.search(r'name="token" value="([^"]+)"', response.text).group(1))
        claims = _decode_sso(token)
        self.assertEqual(
            (claims["sub"], claims["login"], claims["role"]), (self.staff.id, "staff@example.com", "staff")
        )
        self.assertEqual(claims["cids"], sorted(self.staff.company_ids.ids))

    def test_open_admin_role(self):
        self.authenticate("aadmin", "admin-pass-123")
        token = unescape(
            re.search(r'name="token" value="([^"]+)"', self.url_open("/athera_analytics/open").text).group(1)
        )
        self.assertEqual(_decode_sso(token)["role"], "admin")

    def test_open_without_group_is_refused(self):
        self.authenticate("plain", "plain-pass-123")
        self.assertEqual(self.url_open("/athera_analytics/open").status_code, 403)

    def test_open_unconfigured_is_refused(self):
        self.env["ir.config_parameter"].sudo().set_str("athera_analytics.sso_key", "")
        self.authenticate("staff@example.com", "staff-pass-123")
        self.assertEqual(self.url_open("/athera_analytics/open").status_code, 503)

    # --- verify (Analytics login page) ------------------------------------------------------
    def test_verify_returns_identity_only(self):
        status, body = self._call("verify", {"login": "staff@example.com", "password": "staff-pass-123"})
        self.assertEqual(status, 200)
        self.assertEqual(set(body), {"sub", "login", "name", "cids", "role"})
        self.assertEqual((body["sub"], body["role"]), (self.staff.id, "staff"))

    def test_verify_refusals(self):
        cases = [
            ({"login": "staff@example.com", "password": "wrong"}, 401, "invalid_credentials"),
            ({"login": "nobody", "password": "x"}, 401, "invalid_credentials"),
            ({"login": "plain", "password": "plain-pass-123"}, 403, "no_access"),
            ({"login": "staff@example.com"}, 400, "bad_request"),
        ]
        for args, status, error in cases:
            self.assertEqual(self._call("verify", args), (status, {"error": error}), args)

    def test_bad_token_and_unknown_op(self):
        self.assertEqual(self._call("verify", {}, key="f" * 64), (401, {"error": "bad_token"}))
        self.assertEqual(self._call("drop_tables", {}), (400, {"error": "bad_request"}))
        response = self.url_open("/athera_analytics/api", data="{}", headers={"Content-Type": "application/json"})
        self.assertEqual(response.status_code, 401)

    def test_unconfigured_api_is_refused(self):
        self.env["ir.config_parameter"].sudo().set_str("athera_analytics.sso_key", "")
        self.assertEqual(self._call("verify", {})[0], 503)

    # --- GL/TB pull -------------------------------------------------------------------------
    def test_trial_balance_as_user(self):
        move = self.env["account.move"].create(
            {
                "move_type": "entry",
                "date": "2026-03-10",
                "journal_id": self.company_data["default_journal_misc"].id,
                "line_ids": [
                    (0, 0, {"account_id": self.company_data["default_account_expense"].id, "debit": 200.0}),
                    (0, 0, {"account_id": self.company_data["default_account_receivable"].id, "credit": 200.0}),
                ],
            }
        )
        move.action_post()
        args = {"sub": self.staff.id, "date_from": "2026-03-01", "date_to": "2026-03-31"}
        status, body = self._call("trial_balance", args)
        self.assertEqual(status, 200)
        self.assertEqual((body["totals"]["debit"], body["totals"]["credit"]), (200.0, 200.0))
        status, body = self._call("general_ledger", args)
        self.assertEqual(status, 200)
        self.assertEqual(sum(a["debit"] for a in body["accounts"]), 200.0)

    def test_gl_tb_refusals(self):
        period = {"date_from": "2026-03-01", "date_to": "2026-03-31"}
        # admin is in the Analytics group but has no accounting rights: Odoo refuses.
        self.assertEqual(self._call("trial_balance", {"sub": self.admin.id, **period}), (403, {"error": "no_access"}))
        self.assertEqual(self._call("trial_balance", {"sub": self.plain.id, **period}), (403, {"error": "no_access"}))
        self.assertEqual(self._call("trial_balance", {"sub": "1", **period}), (403, {"error": "no_access"}))
        bad_period = {"sub": self.staff.id, "date_from": "2026-03-31", "date_to": "2026-03-01"}
        self.assertEqual(self._call("trial_balance", bad_period), (400, {"error": "bad_request"}))
