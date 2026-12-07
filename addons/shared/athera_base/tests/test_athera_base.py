from odoo.tests import HttpCase, tagged


@tagged("post_install", "-at_install")
class TestAtheraBase(HttpCase):
    def test_company_defaults(self):
        company = self.env.ref("base.main_company")
        self.assertEqual(company.country_id, self.env.ref("base.id"))
        self.assertEqual(company.currency_id, self.env.ref("base.IDR"))
        self.assertEqual(self.env.ref("base.user_admin").tz, "Asia/Jakarta")

    def test_login_page_has_no_database_links(self):
        response = self.url_open("/web/login")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("/web/database/", response.text)
        self.assertIn("Athera Digital Solution", response.text)
        self.assertNotIn("odoo.com?utm_source=db", response.text)
