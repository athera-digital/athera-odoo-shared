from datetime import timedelta

from odoo import fields
from odoo.tests import new_test_user, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged("post_install", "-at_install")
class TestFollowup(AccountTestInvoicingCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.today = fields.Date.today()
        cls.user = new_test_user(cls.env, "fu_user", groups="athera_finance.group_user", company_id=cls.env.company.id)
        partner = cls.env["res.partner"]
        cls.cust_10 = partner.create({"name": "Late Ten", "email": "ten@example.com", "phone": "0812 3456 7890"})
        cls.cust_40 = partner.create({"name": "Late Forty", "email": "forty@example.com", "phone": "+62 813-1111-2222"})
        cls.cust_2 = partner.create({"name": "Late Two", "email": "two@example.com"})
        cls.cust_blocked = partner.create(
            {"name": "Blocked", "email": "b@example.com", "athera_followup_blocked": True}
        )
        cls.cust_excluded = partner.create({"name": "Excluded", "email": "x@example.com"})
        cls.inv_10 = cls._invoice(cls.cust_10, 10, 1_000_000)
        cls.inv_40 = cls._invoice(cls.cust_40, 40, 2_000_000)
        cls._invoice(cls.cust_2, 2, 300_000)
        cls._invoice(cls.cust_blocked, 20, 400_000)
        excluded = cls._invoice(cls.cust_excluded, 20, 500_000)
        excluded.line_ids.filtered(lambda line: line.account_id.account_type == "asset_receivable").no_followup = True
        cls.env.flush_all()

    @classmethod
    def _invoice(cls, partner, days_overdue, amount):
        due = cls.today - timedelta(days=days_overdue)
        invoice = cls.init_invoice("out_invoice", partner=partner, invoice_date=due, amounts=[amount])
        invoice.invoice_payment_term_id = False
        invoice.invoice_date_due = due
        invoice.action_post()
        return invoice

    def _row(self, partner):
        self.env.flush_all()
        self.env["athera.followup.partner"].invalidate_model()
        return self.env["athera.followup.partner"].with_user(self.user).search([("partner_id", "=", partner.id)])

    def test_status_and_next_level(self):
        r10, r40, r2 = self._row(self.cust_10), self._row(self.cust_40), self._row(self.cust_2)
        self.assertEqual(r10.next_level_id, self.env.ref("athera_account_followup.level_reminder_1"))
        self.assertEqual(r10.status, "action")
        self.assertEqual(r10.days_overdue, 10)
        self.assertAlmostEqual(r10.overdue_amount, self.inv_10.amount_residual)
        self.assertEqual(r40.next_level_id, self.env.ref("athera_account_followup.level_final"))
        self.assertFalse(r2.next_level_id)
        self.assertEqual(r2.status, "done")
        self.assertEqual(self._row(self.cust_blocked).status, "blocked")
        self.assertFalse(self._row(self.cust_excluded))

    def test_send_email_then_up_to_date_and_restart(self):
        row = self._row(self.cust_10)
        wizard = (
            self.env["athera.followup.send"]
            .with_user(self.user)
            .with_context(active_model="athera.followup.partner", active_ids=row.ids)
            .create({})
        )
        self.assertEqual(wizard.line_ids.level_id, self.env.ref("athera_account_followup.level_reminder_1"))
        wizard.action_send()
        mail = self.env["mail.mail"].search([("model", "=", "res.partner"), ("res_id", "=", self.cust_10.id)])
        self.assertEqual(len(mail), 1)
        self.assertIn(self.inv_10.name, mail.body_html)
        self.assertIn(self.cust_10, mail.recipient_ids)
        log = self.env["athera.followup.log"].sudo().search([("partner_id", "=", self.cust_10.id)])
        self.assertEqual(
            (log.channel, log.level_id), ("email", self.env.ref("athera_account_followup.level_reminder_1"))
        )
        self.assertAlmostEqual(log.overdue_amount, self.inv_10.amount_residual)
        self.assertEqual(self.cust_10.athera_followup_log_count, 1)
        row = self._row(self.cust_10)
        self.assertEqual(row.last_level_id, self.env.ref("athera_account_followup.level_reminder_1"))
        self.assertEqual(row.status, "done")
        # A reminder older than the oldest overdue item no longer counts: the cycle starts again.
        self.cust_10.athera_followup_date = fields.Datetime.now() - timedelta(days=30)
        self.assertEqual(self._row(self.cust_10).status, "action")

    def test_postpone_and_no_email(self):
        row = self._row(self.cust_40)
        row.action_postpone()
        self.assertEqual(self._row(self.cust_40).status, "waiting")
        self.cust_40.email = False
        wizard = (
            self.env["athera.followup.send"]
            .with_user(self.user)
            .with_context(active_model="athera.followup.partner", active_ids=self._row(self.cust_40).ids)
            .create({})
        )
        result = wizard.action_send()
        self.assertEqual(result["params"]["type"], "warning")
        self.assertFalse(self.env["athera.followup.log"].sudo().search([("partner_id", "=", self.cust_40.id)]))

    def test_whatsapp(self):
        action = self._row(self.cust_40).action_whatsapp()
        self.assertTrue(action["url"].startswith("https://wa.me/6281311112222?text="))
        self.assertIn("Late%20Forty", action["url"])
        log = self.env["athera.followup.log"].sudo().search([("partner_id", "=", self.cust_40.id)])
        self.assertEqual(log.channel, "whatsapp")
        self.assertEqual(self._row(self.cust_40).status, "done")

    def test_overview_views_menus(self):
        overview = self.env["athera.finance.overview"].with_user(self.user)
        card = overview.search(overview.action_open()["domain"])
        rows = self.env["athera.followup.partner"].sudo().search(card.action_open_followup()["domain"])
        self.assertEqual(card.followup_count, len(rows))
        self.assertGreaterEqual(card.followup_count, 2)
        self.assertIn("followup_count", card.overview_figures()[0])
        for model, views in (
            ("athera.followup.partner", ("list", "pivot", "graph", "search")),
            ("athera.followup.log", ("list", "pivot", "graph", "search")),
            ("athera.followup.send", ("form",)),
        ):
            result = self.env[model].with_user(self.user).get_views([(False, v) for v in views])
            self.assertEqual(set(result["views"]), set(views), model)
        self.env["athera.followup.level"].sudo().get_views([(False, "list"), (False, "form"), (False, "search")])
        self.env["res.partner"].with_user(self.user).get_views([(False, "form")])
        menus = self.env["ir.ui.menu"].with_user(self.user)._visible_menu_ids()
        self.assertIn(self.env.ref("athera_account_followup.menu_followup_partner").id, menus)
        self.assertNotIn(self.env.ref("athera_account_followup.menu_followup_level").id, menus)
