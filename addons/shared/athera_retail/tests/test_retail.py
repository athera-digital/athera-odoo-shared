import io
import json
from datetime import datetime, timedelta

import openpyxl
from lxml import etree

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, new_test_user, tagged

from odoo.addons.point_of_sale.tests.common import TestPoSCommon


@tagged("post_install", "-at_install")
class TestRetail(TestPoSCommon, HttpCase):
    @classmethod
    @TestPoSCommon.setup_chart_template("id")
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.tz = "Asia/Jakarta"
        cls.report = cls.env["athera.retail.report"]
        cls.company.vat = "0000000000000004"
        ref = cls.env["account.chart.template"].ref
        ppn, exempt = ref("tax_ST4"), ref("tax_ST2")
        category = cls.env.ref("product.product_category_goods")
        cls.goods = cls.create_product("Sabun Uji", category, 100_000, tax_ids=ppn.ids)
        cls.service = cls.create_product("Jasa Bungkus Uji", category, 50_000, tax_ids=ppn.ids)
        cls.service.write({"type": "service", "is_storable": False})
        cls.rice = cls.create_product("Beras Uji", category, 20_000, tax_ids=exempt.ids)
        cls.untaxed = cls.create_product("Barang Tanpa Pajak Uji", category, 10_000)

    def setUp(self):
        super().setUp()
        self.config = self.basic_config
        self.open_new_session()
        self.today = fields.Date.context_today(self.report)
        self._create_orders(
            [
                {"pos_order_lines_ui_args": [(self.goods, 2)], "payments": [(self.cash_pm1, 222_000)]},
                {"pos_order_lines_ui_args": [(self.service, 1)], "payments": [(self.bank_pm1, 55_500)]},
                {"pos_order_lines_ui_args": [(self.rice, 1)], "payments": [(self.cash_pm1, 20_000)]},
                {"pos_order_lines_ui_args": [(self.untaxed, 1)], "payments": [(self.cash_pm1, 10_000)]},
                # refund of one Sabun: nets into the same day
                {"pos_order_lines_ui_args": [(self.goods, -1)], "payments": [(self.cash_pm1, -111_000)]},
                # invoiced order: reported through e-Faktur, left out
                {
                    "pos_order_lines_ui_args": [(self.goods, 3)],
                    "payments": [(self.bank_pm1, 333_000)],
                    "customer": self.customer,
                    "is_invoiced": True,
                },
            ]
        )

    def _recap(self, **kwargs):
        return self.report.ppn_digunggung(self.today.year, self.today.month, **kwargs)

    def test_rows(self):
        values = self._recap()
        rows = {(r["trx_code"], r["good_service"]): r for r in values["rows"]}
        self.assertEqual(set(rows), {("Normal", "A"), ("Normal", "B"), ("08", "A"), ("NoVAT", "A")})
        goods = rows[("Normal", "A")]
        # 2 x 100,000 - 1 x 100,000; DPP nilai lain 11/12; PPN 12 % of it = 11 % booked in POS
        self.assertEqual(
            (goods["base"], goods["other_base"], goods["vat"], goods["stlg"], goods["booked_tax"]),
            (100_000, 91_667, 11_000, 0, 11_000),
        )
        self.assertEqual(
            (goods["lampiran"], goods["buyer_id_opt"], goods["buyer_id_number"]), ("I.A.5", "NIK", "0" * 16)
        )
        self.assertEqual(goods["date"], self.today.isoformat())
        self.assertTrue(goods["buyer_name"].startswith(f"PENJUALAN {self.config.name} "))
        service = rows[("Normal", "B")]
        self.assertEqual((service["base"], service["other_base"], service["vat"]), (50_000, 45_833, 5_500))
        exempt = rows[("08", "A")]
        self.assertEqual(
            (exempt["lampiran"], exempt["base"], exempt["other_base"], exempt["vat"]), ("I.A.9", 20_000, 20_000, 2_400)
        )
        untaxed = rows[("NoVAT", "A")]
        self.assertEqual(
            (untaxed["lampiran"], untaxed["base"], untaxed["other_base"], untaxed["vat"]), ("I.B", 10_000, 10_000, 0)
        )
        self.assertEqual(values["totals"]["base"], 180_000)
        self.assertEqual(values["totals"]["vat"], 18_900)
        self.assertEqual(values["invoiced_left_out"], 1)
        self.assertEqual(values["warnings"], [])
        self.assertEqual(len({r["serial"] for r in values["rows"]}), 4)

    def test_discount_line_follows_goods(self):
        # promotion / discount lines are negative-price service products in CE (pos_loyalty, pos_discount)
        ppn = self.env["account.chart.template"].ref("tax_ST4")
        category = self.env.ref("product.product_category_goods")
        promo = self.create_product("Diskon Promo Uji", category, -10_000, tax_ids=ppn.ids)
        promo.write({"type": "service", "is_storable": False})
        self._create_orders(
            [{"pos_order_lines_ui_args": [(self.goods, 1), (promo, 1)], "payments": [(self.cash_pm1, 99_900)]}]
        )
        rows = {(r["trx_code"], r["good_service"]): r for r in self._recap()["rows"]}
        self.assertEqual(rows[("Normal", "A")]["base"], 190_000)
        self.assertEqual(rows[("Normal", "B")]["base"], 50_000)

    def test_filters_and_bad_input(self):
        other_month = self.today.replace(day=1) - timedelta(days=1)
        self.assertEqual(self.report.ppn_digunggung(other_month.year, other_month.month)["rows"], [])
        self.assertEqual(self._recap(config_ids=self.other_currency_config.ids)["rows"], [])
        self.assertEqual(len(self._recap(config_ids=self.config.ids)["rows"]), 4)
        with self.assertRaises(UserError):
            self.report.ppn_digunggung(self.today.year, 13)
        user = new_test_user(self.env, "retail_plain", groups="base.group_user")
        with self.assertRaises(AccessError):
            self.report.with_user(user).ppn_digunggung(self.today.year, self.today.month)

    def test_xml(self):
        xml = self.report.ppn_digunggung_xml(self.today.year, self.today.month)
        root = etree.fromstring(xml.encode())
        self.assertEqual(root.tag, "RetailInvoiceBulk")
        self.assertEqual(root.get("{http://www.w3.org/2001/XMLSchema-instance}noNamespaceSchemaLocation"), "schema.xsd")
        self.assertEqual(
            [child.tag for child in root], ["TIN", "TaxPeriodMonth", "TaxPeriodYear", "ListOfRetailInvoice"]
        )
        self.assertEqual(root.findtext("TIN"), "0000000000000004")
        self.assertEqual(root.findtext("TaxPeriodMonth"), str(self.today.month))
        invoices = root.findall("ListOfRetailInvoice/RetailInvoice")
        self.assertEqual(len(invoices), 4)
        self.assertEqual(
            [child.tag for child in invoices[0]],
            [
                "TrxCode",
                "BuyerName",
                "BuyerIdOpt",
                "BuyerIdNumber",
                "GoodServiceOpt",
                "SerialNo",
                "TransactionDate",
                "TaxBaseSellingPrice",
                "OtherTaxBaseSellingPrice",
                "VAT",
                "STLG",
                "Info",
            ],
        )
        normal_goods = next(
            i for i in invoices if i.findtext("TrxCode") == "Normal" and i.findtext("GoodServiceOpt") == "A"
        )
        self.assertEqual(
            [normal_goods.findtext(tag) for tag in ("TaxBaseSellingPrice", "OtherTaxBaseSellingPrice", "VAT", "STLG")],
            ["100000", "91667", "11000", "0"],
        )
        self.company.vat = False
        with self.assertRaises(UserError):
            self.report.ppn_digunggung_xml(self.today.year, self.today.month)
        self.company.vat = "0000000000000004"
        other_month = self.today.replace(day=1) - timedelta(days=1)
        with self.assertRaises(UserError):
            self.report.ppn_digunggung_xml(other_month.year, other_month.month)

    def test_wizard_xlsx_xml_and_screen(self):
        wizard = self.env["athera.retail.wizard"].create({"year": self.today.year, "month": str(self.today.month)})
        wizard.action_xlsx()
        book = openpyxl.load_workbook(io.BytesIO(wizard.file_data.content))
        rows = list(book["PPN Digunggung"].iter_rows(values_only=True))
        self.assertEqual(rows[8][0], "Total")
        self.assertEqual(rows[8][6:9], (180_000, 167_500, 18_900))
        wizard.action_xml()
        self.assertTrue(wizard.file_name.endswith(".xml"))
        self.assertIn(b"<RetailInvoiceBulk", wizard.file_data.content)
        action = wizard.action_show()
        html, _type = self.env["ir.actions.report"]._render_qweb_html(
            "athera_retail.report_retail", wizard.ids, data=action["data"]
        )
        self.assertIn("PPN Digunggung (POS)", html.decode())
        self.assertIn("I.A.9", html.decode())

    def test_json2_api(self):
        key = (
            self.env["res.users.apikeys"]
            .with_user(self.env.user)
            ._generate(scope="rpc", name="retail", expiration_date=datetime.now() + timedelta(hours=1))
        )
        response = self.url_open(
            "/json/2/athera.retail.report/ppn_digunggung",
            data=json.dumps({"year": self.today.year, "month": self.today.month, "company_id": self.company.id}),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["totals"]["vat"], 18_900)
