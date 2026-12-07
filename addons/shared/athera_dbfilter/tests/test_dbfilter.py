from unittest.mock import MagicMock, patch

from odoo.http import router
from odoo.tests import TransactionCase, tagged

from odoo.addons import athera_dbfilter

DBS = ["acme_prod", "acme_stg", "beta_prod"]


def fake_request(header=None):
    req = MagicMock()
    req.httprequest.environ = {athera_dbfilter.HEADER: header} if header else {}
    return req


@tagged("post_install", "-at_install")
class TestDbFilter(TransactionCase):
    def run_filter(self, header, proxy_mode=True):
        with (
            patch.object(athera_dbfilter, "request", fake_request(header)),
            patch.dict(athera_dbfilter.config.options, {"proxy_mode": proxy_mode}),
            patch.object(athera_dbfilter, "_original_db_filter", return_value=["original"]) as original,
        ):
            return athera_dbfilter.db_filter(DBS, "host"), original

    def test_header_selects_database(self):
        result, original = self.run_filter("^acme_prod$")
        self.assertEqual(result, ["acme_prod"])
        original.assert_not_called()

    def test_header_must_match_whole_name(self):
        result, _ = self.run_filter("acme")
        self.assertEqual(result, [])

    def test_no_header_falls_back_to_dbfilter(self):
        result, original = self.run_filter(None)
        self.assertEqual(result, ["original"])
        original.assert_called_once_with(DBS, "host")

    def test_header_ignored_without_proxy_mode(self):
        result, _ = self.run_filter("^acme_prod$", proxy_mode=False)
        self.assertEqual(result, ["original"])

    def test_router_is_patched_when_loaded_server_wide(self):
        self.assertIs(router.db_filter, athera_dbfilter.db_filter)
