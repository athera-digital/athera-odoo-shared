import io
import json
from datetime import datetime, timedelta

import openpyxl

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, new_test_user, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged("post_install", "-at_install")
class TestFnb(AccountTestInvoicingCommon, HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.report = cls.env["athera.fnb.report"]
        cls.company.athera_pbjt_rate = 10
        cls.company.action_athera_create_pbjt_tax()
        cls.pbjt = cls.company.athera_pbjt_tax_id
        Product = cls.env["product.product"]
        cls.rice = Product.create({"name": "Beras Uji", "type": "consu", "standard_price": 12_000})
        cls.egg = Product.create({"name": "Telur Uji", "type": "consu", "standard_price": 2_000})
        cls.menu = Product.create(
            {"name": "Nasi Goreng Uji", "type": "consu", "list_price": 30_000, "taxes_id": [Command.set(cls.pbjt.ids)]}
        )
        cls.service = Product.create(
            {"name": "Service Charge Uji", "type": "service", "list_price": 0, "taxes_id": [Command.set(cls.pbjt.ids)]}
        )
        cls.env["mrp.bom"].create(
            {
                "product_tmpl_id": cls.menu.product_tmpl_id.id,
                "type": "phantom",
                "product_qty": 1,
                "bom_line_ids": [
                    Command.create({"product_id": cls.rice.id, "product_qty": 0.2}),
                    Command.create({"product_id": cls.egg.id, "product_qty": 1}),
                ],
            }
        )
        # March 2026: 2 x Nasi Goreng 30,000 + 5 % service charge 3,000, both with PBJT 10 %
        cls._invoice("2026-03-10", [(cls.menu, 2, 30_000, cls.pbjt), (cls.service, 1, 3_000, cls.pbjt)])
        cls._invoice("2026-03-11", [(cls.menu, 1, 1_000, cls.tax_sale_a)])  # other tax: not PBJT
        cls._invoice("2026-03-12", [(cls.menu, 1, 50_000, cls.pbjt)], post=False)  # draft: ignored
        cogs = cls.env["account.account"].create(
            {"code": "995990", "name": "HPP Uji", "account_type": "expense_direct_cost"}
        )
        stock = cls.env["account.account"].create(
            {"code": "115990", "name": "Persediaan Uji", "account_type": "asset_current"}
        )
        move = cls.env["account.move"].create(
            {
                "move_type": "entry",
                "date": "2026-03-31",
                "journal_id": cls.company_data["default_journal_misc"].id,
                "line_ids": [
                    Command.create({"account_id": cogs.id, "debit": 16_000, "credit": 0.0, "name": "hpp"}),
                    Command.create({"account_id": stock.id, "debit": 0.0, "credit": 16_000, "name": "persediaan"}),
                ],
            }
        )
        move.action_post()

    @classmethod
    def _invoice(cls, date, lines, post=True):
        move = cls.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": cls.partner_a.id,
                "invoice_date": date,
                "invoice_line_ids": [
                    Command.create(
                        {"product_id": p.id, "quantity": qty, "price_unit": price, "tax_ids": [Command.set(tax.ids)]}
                    )
                    for p, qty, price, tax in lines
                ],
            }
        )
        if post:
            move.action_post()
        return move

    def test_pbjt_tax_setup_once(self):
        self.assertTrue(self.pbjt.athera_is_pbjt)
        self.assertEqual(self.pbjt.amount, 10)
        self.assertFalse(self.pbjt.price_include)
        tax_lines = self.pbjt.invoice_repartition_line_ids.filtered(lambda line: line.repartition_type == "tax")
        self.assertEqual(tax_lines.account_id.name, "Utang PBJT")
        self.company.action_athera_create_pbjt_tax()
        self.assertEqual(self.company.athera_pbjt_tax_id, self.pbjt)
        accounts = self.env["account.account"].search(
            [("name", "=", "Utang PBJT"), ("company_ids", "in", self.company.id)]
        )
        self.assertEqual(len(accounts), 1)
        self.company.athera_pbjt_rate = 11
        with self.assertRaises(UserError):
            self.company.action_athera_create_pbjt_tax()

    def test_pbjt_monthly(self):
        values = self.report.pbjt_monthly(2026)
        march = values["months"][2]
        self.assertEqual((march["base"], march["tax"]), (63_000, 6_300))  # food + service charge, 10 %
        self.assertEqual(values["totals"], {"base": 63_000, "tax": 6_300})
        self.assertEqual(values["months"][3]["base"], 0)

    def test_food_cost(self):
        values = self.report.food_cost("2026-03-01", "2026-03-31")
        item = next(i for i in values["items"] if i["product"] == "Nasi Goreng Uji")
        self.assertEqual(item["cost"], 4_400)  # 0.2 kg x 12,000 + 1 x 2,000
        self.assertEqual(item["food_cost_pct"], 14.67)
        self.assertEqual(values["period"], {"sales": 64_000, "cogs": 16_000, "food_cost_pct": 25.0})

    def test_access_and_bad_input(self):
        with self.assertRaises(UserError):
            self.report.food_cost("2026-03-31", "2026-03-01")
        user = new_test_user(self.env, "fnb_plain", groups="base.group_user")
        with self.assertRaises(AccessError):
            self.report.with_user(user).pbjt_monthly(2026)

    def test_wizard_xlsx_and_screen(self):
        wizard = self.env["athera.fnb.wizard"].create(
            {"year": 2026, "date_from": "2026-03-01", "date_to": "2026-03-31"}
        )
        wizard.action_xlsx()
        book = openpyxl.load_workbook(io.BytesIO(wizard.xlsx_file.content))
        self.assertEqual(book.sheetnames, ["PBJT", "Food cost"])
        pbjt_rows = list(book["PBJT"].iter_rows(values_only=True))
        self.assertEqual(pbjt_rows[16][:3], ("Total", 63_000, 6_300))
        action = wizard.action_show()
        html, _type = self.env["ir.actions.report"]._render_qweb_html(
            "athera_fnb.report_fnb", wizard.ids, data=action["data"]
        )
        self.assertIn("Rekap PBJT 2026", html.decode())
        self.assertIn("Nasi Goreng Uji", html.decode())

    def test_json2_api(self):
        key = (
            self.env["res.users.apikeys"]
            .with_user(self.env.user)
            ._generate(scope="rpc", name="fnb", expiration_date=datetime.now() + timedelta(hours=1))
        )
        response = self.url_open(
            "/json/2/athera.fnb.report/pbjt_monthly",
            data=json.dumps({"year": 2026, "company_id": self.company.id}),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["totals"]["tax"], 6_300)
