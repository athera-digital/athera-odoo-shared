from odoo.fields import Command
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged("post_install", "-at_install")
class TestNonPkp(AccountTestInvoicingCommon):
    @classmethod
    @AccountTestInvoicingCommon.setup_country("id")
    def setUpClass(cls):
        super().setUpClass()
        cls.pkp = cls.company_data["company"]
        cls.pkp_ppn = cls.pkp.account_sale_tax_id
        # A product shared by every company, with PPN, as module data or a consultant creates it.
        cls.fee = cls.env["product.product"].create(
            {"name": "Biaya Sopir Uji", "type": "service", "list_price": 100000, "company_id": False}
        )
        cls.fee.taxes_id = cls.pkp_ppn
        # Loading the chart of a second company gives its default PPN to the shared product.
        cls.other_data = cls.setup_other_company(name="Usaha Non-PKP Uji")
        cls.non_pkp = cls.other_data["company"]
        cls.non_pkp_ppn = cls.non_pkp.account_sale_tax_id

    def _taxes_of(self, company):
        return self.fee.with_company(company).sudo().taxes_id.filtered(lambda t: t.company_id == company)

    def _set_non_pkp(self):
        self.non_pkp.vat_disabled = True

    def test_available_for_indonesia(self):
        self.assertTrue(self.pkp.vat_disabled_available)
        self.assertTrue(self.non_pkp.vat_disabled_available)

    def test_chart_gives_ppn_to_shared_products(self):
        # The gap this module closes: without the setting the non-PKP company gets PPN on shared products.
        self.assertTrue(self.non_pkp_ppn)
        self.assertEqual(self._taxes_of(self.non_pkp), self.non_pkp_ppn)

    def test_non_pkp_has_no_ppn_on_sales(self):
        self._set_non_pkp()
        self.assertFalse(self.non_pkp.account_sale_tax_id)
        self.assertFalse(self._taxes_of(self.non_pkp))
        domain = [("company_id", "=", self.non_pkp.id), ("type_tax_use", "=", "sale")]
        self.assertFalse(self.env["account.tax"].search(domain))
        # The PKP company in the same database keeps its PPN.
        self.assertEqual(self._taxes_of(self.pkp), self.pkp_ppn)
        self.assertTrue(self.pkp_ppn.active)

    def test_other_sales_taxes_stay_active(self):
        # PBJT (regional tax) is a sales tax too: a non-PKP restaurant or hotel still collects it.
        pbjt = self.env["account.tax"].create(
            {"name": "PBJT 10% Uji", "amount": 10, "type_tax_use": "sale", "company_id": self.non_pkp.id}
        )
        self._set_non_pkp()
        self.assertTrue(pbjt.active)
        self.assertFalse(self.non_pkp_ppn.active)
        self.non_pkp.vat_disabled = False
        self.assertTrue(pbjt.active)

    def test_non_pkp_invoice_has_no_tax(self):
        self._set_non_pkp()
        invoice = self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "journal_id": self.other_data["default_journal_sale"].id,
                "partner_id": self.partner_a.id,
                "invoice_line_ids": [Command.create({"product_id": self.fee.id, "price_unit": 100000})],
            }
        )
        self.assertEqual(invoice.company_id, self.non_pkp)
        self.assertFalse(invoice.invoice_line_ids.tax_ids)
        self.assertEqual(invoice.amount_tax, 0)
        self.assertEqual(invoice.amount_total, 100000)

    def test_new_product_in_non_pkp_has_no_ppn(self):
        self._set_non_pkp()
        # A user working in the non-PKP company only.
        env = self.env(context=dict(self.env.context, allowed_company_ids=self.non_pkp.ids))
        product = env["product.product"].create({"name": "Jasa Uji"})
        self.assertFalse(product.taxes_id)

    def test_becoming_pkp_restores_ppn(self):
        self._set_non_pkp()
        self.non_pkp.vat_disabled = False
        self.assertEqual(self.non_pkp.account_sale_tax_id, self.non_pkp_ppn)
        self.assertTrue(self.non_pkp_ppn.active)
        self.assertEqual(self._taxes_of(self.non_pkp), self.non_pkp_ppn)
