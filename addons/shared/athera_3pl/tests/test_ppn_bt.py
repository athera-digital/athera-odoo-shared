from lxml import etree

from odoo.exceptions import ValidationError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged("post_install", "-at_install")
class TestPpnBesaranTertentu(AccountTestInvoicingCommon):
    @classmethod
    @AccountTestInvoicingCommon.setup_country("id")
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.company_data["company"]
        cls.company.write({"street": "Jl. Uji 1", "phone": "12345", "vat": "1234567890123456"})
        cls.company.action_athera_create_ppn_bt_tax()
        cls.bt_tax = cls.company.athera_ppn_bt_tax_id
        cls.ppn_tax = cls.env["account.chart.template"].with_company(cls.company).ref("tax_ST4")
        cls.customer = cls.env["res.partner"].create(
            {
                "name": "PT Pelanggan Ekspedisi Uji",
                "vat": "1234567890123457",
                "country_id": cls.env.ref("base.id").id,
                "l10n_id_kode_transaksi": "05",
            }
        )
        cls.freight = cls.env["product.product"].create(
            {"name": "Jasa Pengurusan Transportasi Uji", "type": "service", "taxes_id": [(6, 0, cls.bt_tax.ids)]}
        )

    def _invoice(self, lines, kode="05"):
        move = self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": self.customer.id,
                "invoice_date": "2026-11-30",
                "l10n_id_kode_transaksi": kode,
                "invoice_line_ids": [
                    (0, 0, {"product_id": self.freight.id, "price_unit": price, "tax_ids": [(6, 0, tax.ids)]})
                    for price, tax in lines
                ],
            }
        )
        move.action_post()
        return move

    def _xml_lines(self, move):
        move.download_efaktur()
        tree = etree.fromstring(move.l10n_id_coretax_document._generate_efaktur_invoice())
        self.assertEqual(tree.findtext(".//TrxCode"), move.l10n_id_kode_transaksi)
        fields = ("TaxBase", "OtherTaxBase", "VATRate", "VAT")
        return [{f: el.findtext(f) for f in fields} for el in tree.iter("GoodService")]

    def test_tax_created_once(self):
        self.company.action_athera_create_ppn_bt_tax()
        domain = [("company_id", "=", self.company.id), ("athera_is_ppn_bt", "=", True)]
        self.assertEqual(self.env["account.tax"].search_count(domain), 1)
        self.assertEqual(self.bt_tax.amount, 1.1)

        def tax_account(tax):
            return tax.invoice_repartition_line_ids.filtered(lambda r: r.repartition_type == "tax").account_id

        self.assertEqual(tax_account(self.bt_tax), tax_account(self.ppn_tax))

    def test_code_05_invoice_and_xml(self):
        """PMK 11/2025 Pasal 17: 10 % x 11/12 x 12 % x 10,000,000 = 110,000."""
        move = self._invoice([(10_000_000, self.bt_tax)])
        self.assertEqual(move.amount_tax, 110_000)
        self.assertEqual(
            self._xml_lines(move),
            [{"TaxBase": "10000000.00", "OtherTaxBase": "9166666.67", "VATRate": "12", "VAT": "110000.00"}],
        )

    def test_code_05_xml_vat_matches_invoice_tax(self):
        move = self._invoice([(1_234_567, self.bt_tax), (89_900, self.bt_tax)])
        lines = self._xml_lines(move)
        self.assertEqual([line["OtherTaxBase"] for line in lines], ["1131686.42", "82408.33"])
        self.assertEqual(sum(float(line["VAT"]) for line in lines), move.amount_tax)  # 13,580.24 + 988.90

    def test_code_04_invoice_unchanged(self):
        self.customer.l10n_id_kode_transaksi = "04"
        move = self._invoice([(10_000_000, self.ppn_tax)], kode="04")
        self.assertEqual(
            self._xml_lines(move),
            [{"TaxBase": "10000000.00", "OtherTaxBase": "9166666.67", "VATRate": "12", "VAT": "1100000.00"}],
        )

    def test_wrong_code_or_mixed_taxes_refused(self):
        wrong_code = self._invoice([(1_000_000, self.bt_tax)], kode="04")
        with self.assertRaisesRegex(ValidationError, "kode transaksi 05"):
            wrong_code.download_efaktur()
        mixed = self._invoice([(1_000_000, self.bt_tax), (500_000, self.ppn_tax)])
        with self.assertRaisesRegex(ValidationError, "tidak boleh digabung dengan pajak lain"):
            mixed.download_efaktur()
