import base64
import hashlib
import hmac
import json
import re
from html import unescape

from odoo.tests import BaseCase, HttpCase, new_test_user, tagged

from ..token import build_token

KEY = "0123456789abcdef" * 4
# Same vector as athera-insight apps/web/src/lib/sso.test.ts: change both or neither.
VECTOR = (
    "ait1.eyJhdWQiOiJhdGhlcmEtaW5zaWdodCIsImNpZHMiOlsxLDJdLCJleHAiOjE3NjUwMDAwNjAsImlhdCI6MTc2NTAwMDAwMCwiaXNzIjoib2Rv"
    "byIsImp0aSI6IjAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwIiwibmFtZSI6IkJ1ZGkgU2FudG9zb1x1MDBlOSIsInN1YiI6NywidGVu"
    "YW50IjoiZGVtbyIsInYiOjF9.p4xd4Lpu7WQOwB_KZPm_RF8CYinkUBazEUQsWbo4N9c"
)

VECTOR_ROLES = (
    "ait1.eyJhdWQiOiJhdGhlcmEtaW5zaWdodCIsImNpZHMiOlsxLDJdLCJleHAiOjE3NjUwMDAwNjAsImlhdCI6MTc2NTAwMDAwMCwiaXNzIjoib2Rv"
    "byIsImp0aSI6IjAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwIiwibmFtZSI6IkJ1ZGkgU2FudG9zb1x1MDBlOSIsInJvbGVzIjpbImZp"
    "bmFuY2UiLCJzYWxlcyJdLCJzdWIiOjcsInRlbmFudCI6ImRlbW8iLCJ2IjoxfQ.5p1wLi8hvy3Bk5px0k5Gn7WChfWJtYHyxWkYvHGinMo"
)


def decode(token):
    prefix, body, sig = token.split(".")
    expected = hmac.new(KEY.encode(), f"{prefix}.{body}".encode(), hashlib.sha256).digest()
    assert base64.urlsafe_b64decode(sig + "=" * (-len(sig) % 4)) == expected
    return json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))


@tagged("post_install", "-at_install")
class TestToken(BaseCase):
    def test_fixed_vector(self):
        token = build_token(KEY, "demo", 7, "Budi  Santosoé", [2, 1, 2], 1765000000, "0" * 32)
        self.assertEqual(token, VECTOR)

    def test_fixed_vector_with_roles(self):
        roles = ["sales", "finance", "sales"]
        token = build_token(KEY, "demo", 7, "Budi  Santosoé", [2, 1], 1765000000, "0" * 32, roles)
        self.assertEqual(token, VECTOR_ROLES)

    def test_rejects_bad_input(self):
        for key, tenant, cids in [("short", "demo", [1]), (KEY, "Demo-1", [1]), (KEY, "demo", [])]:
            with self.assertRaises(ValueError):
                build_token(key, tenant, 1, "x", cids, 0, "0" * 32)
        with self.assertRaises(ValueError):
            build_token(KEY, "demo", 1, "x", [1], 0, "0" * 32, ["root"])


@tagged("post_install", "-at_install")
class TestOpen(HttpCase):
    def setUp(self):
        super().setUp()
        params = self.env["ir.config_parameter"].sudo()
        params.set_str("athera_insight.tenant", "demo")
        params.set_str("athera_insight.sso_key", KEY)
        self.company2 = self.env["res.company"].create({"name": "Second Co"})
        self.user = new_test_user(self.env, login="insight", groups="base.group_user,athera_insight.group_insight_user")
        self.user.write({"company_ids": [(4, self.company2.id)]})
        new_test_user(self.env, login="plain", groups="base.group_user")

    def test_user_gets_auto_post_form_with_token(self):
        self.authenticate("insight", "insight")
        response = self.url_open("/athera_insight/open")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertIn('action="https://insight.athera-digital.com/sso"', response.text)
        token = unescape(re.search(r'name="token" value="([^"]+)"', response.text).group(1))
        claims = decode(token)
        self.assertEqual(claims["tenant"], "demo")
        self.assertEqual(claims["sub"], self.user.id)
        self.assertEqual(claims["cids"], sorted(self.user.company_ids.ids))
        self.assertEqual(claims["exp"] - claims["iat"], 60)
        self.assertNotIn("login", claims)
        self.assertEqual(claims["roles"], [])

    def test_user_without_group_is_refused(self):
        self.authenticate("plain", "plain")
        self.assertEqual(self.url_open("/athera_insight/open").status_code, 403)

    def test_unconfigured_database_is_refused(self):
        self.env["ir.config_parameter"].sudo().set_str("athera_insight.sso_key", "")
        self.authenticate("insight", "insight")
        self.assertEqual(self.url_open("/athera_insight/open").status_code, 503)


@tagged("post_install", "-at_install")
class TestRoles(HttpCase):
    """Runs in the Makefile's second DB (account, sale, point_of_sale, stock installed by the vertical modules)."""

    def setUp(self):
        super().setUp()
        if not self.env.ref("stock.group_stock_user", raise_if_not_found=False):
            self.skipTest("needs account, sales_team, point_of_sale and stock")
        params = self.env["ir.config_parameter"].sudo()
        params.set_str("athera_insight.tenant", "demo")
        params.set_str("athera_insight.sso_key", KEY)

    def roles_of(self, groups):
        login = f"r{len(groups)}_{abs(hash(groups)) % 10**6}"
        new_test_user(self.env, login=login, groups=f"base.group_user,athera_insight.group_insight_user{groups}")
        self.authenticate(login, login)
        response = self.url_open("/athera_insight/open")
        return decode(unescape(re.search(r'name="token" value="([^"]+)"', response.text).group(1)))["roles"]

    def test_roles_follow_odoo_groups(self):
        self.assertEqual(self.roles_of(""), [])
        self.assertEqual(self.roles_of(",account.group_account_readonly"), ["finance"])
        self.assertEqual(self.roles_of(",point_of_sale.group_pos_user"), ["sales"])
        both = ",stock.group_stock_user,sales_team.group_sale_salesman"
        self.assertEqual(self.roles_of(both), ["inventory", "sales"])
        self.assertIn("admin", self.roles_of(",base.group_system"))
