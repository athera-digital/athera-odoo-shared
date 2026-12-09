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

    def test_login_page_uses_athera_brand(self):
        response = self.url_open("/web/login")
        self.assertIn("<title>Athera</title>", response.text)
        self.assertIn("/athera_base/static/img/favicon.ico", response.text)
        self.assertNotIn("/web/static/img/favicon.ico", response.text)
        # Default company logo -> Athera logo; an uploaded logo replaces it.
        self.assertIn("/athera_base/static/img/athera-logo.webp", response.text)
        self.env.ref("base.main_company").logo = self.env.ref("base.main_company").partner_id.avatar_128
        response = self.url_open("/web/login")
        self.assertNotIn("/athera_base/static/img/athera-logo.webp", response.text)
        self.assertIn("/web/binary/company_logo", response.text)

    def test_brand_assets_are_served(self):
        for path in ("favicon.ico", "apple-icon.png", "athera-logo.webp"):
            response = self.url_open(f"/athera_base/static/img/{path}")
            self.assertEqual(response.status_code, 200, path)
