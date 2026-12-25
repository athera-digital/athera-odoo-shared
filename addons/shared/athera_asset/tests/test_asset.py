from datetime import date
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import new_test_user, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.athera_asset.models.depreciation import month_index, schedule

VIEWS = ("list", "form", "pivot", "graph", "search")
TODAY = date(2026, 12, 19)


@tagged("post_install", "-at_install")
class TestAtheraAsset(AccountTestInvoicingCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.fiscalyear_last_month = "12"
        cls.env.user.write({"group_ids": [(4, cls.env.ref("athera_asset.group_manager").id)]})
        account = cls.env["account.account"]
        cls.acc_asset = account.create({"code": "151900", "name": "Equipment Test", "account_type": "asset_fixed"})
        cls.acc_accum = account.create(
            {"code": "151990", "name": "Accumulated Depreciation Test", "account_type": "asset_fixed"}
        )
        cls.acc_expense = account.create({"code": "651900", "name": "Depreciation Test", "account_type": "expense"})
        cls.acc_disposal = account.create(
            {"code": "791900", "name": "Disposal Gain/Loss Test", "account_type": "income_other"}
        )
        cls.acc_clearing = account.create(
            {"code": "219900", "name": "Clearing Test", "account_type": "liability_current"}
        )
        cls.acc_impair = account.create({"code": "659900", "name": "Impairment Test", "account_type": "expense"})
        cls.category = cls.env["athera.asset.category"].create(
            {
                "name": "Office Equipment",
                "fiscal_group": "g1",
                "method": "linear",
                "months": 48,
                "account_asset_id": cls.acc_asset.id,
                "account_depreciation_id": cls.acc_accum.id,
                "account_expense_id": cls.acc_expense.id,
                "account_disposal_id": cls.acc_disposal.id,
                "journal_id": cls.company_data["default_journal_misc"].id,
            }
        )
        cls.user = new_test_user(cls.env, "asset_user", groups="athera_asset.group_user", company_id=cls.company.id)
        cls.manager = new_test_user(
            cls.env, "asset_manager", groups="athera_asset.group_manager", company_id=cls.company.id
        )

    def setUp(self):
        super().setUp()
        patcher = patch.object(fields.Date, "context_today", lambda *a, **k: TODAY)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _asset(self, acquired, value=4_800_000, confirm=True, **values):
        asset = (
            self.env["athera.asset"]
            .with_user(self.user)
            .create(
                {
                    "name": "Laptop",
                    "category_id": self.category.id,
                    "acquisition_date": acquired,
                    "original_value": value,
                    **values,
                }
            )
        )
        if confirm:
            asset.action_confirm()
        return asset

    def _balance(self, account, moves=None):
        domain = [("account_id", "=", account.id), ("parent_state", "=", "posted")]
        if moves is not None:
            domain.append(("move_id", "in", moves.ids))
        return sum(self.env["account.move.line"].search(domain).mapped("balance"))

    def _fiscal(self, asset):
        return {line.fiscal_year: line for line in asset.fiscal_line_ids}

    # ------------------------------------------------------------------
    def test_engine_straight_line(self):
        rows = schedule(
            month_index(date(2026, 1, 1)), month_index(date(2029, 12, 1)), 4_000_000, "linear", 48, 12, round
        )
        self.assertEqual(len(rows), 48)
        self.assertEqual(sum(amount for _m, amount in rows), 4_000_000)
        self.assertEqual(rows[0][1], round(4_000_000 / 48))

    def test_straight_line_board(self):
        asset = self._asset("2026-03-10", salvage_value=480_000, confirm=False)
        self.assertEqual(asset.depreciation_start, date(2026, 3, 1))
        asset.action_confirm()
        self.assertEqual(asset.state, "running")
        self.assertEqual(len(asset.line_ids), 48)
        self.assertEqual(sum(asset.line_ids.mapped("amount")), 4_320_000)
        self.assertEqual(asset.line_ids[0].amount, 90_000)
        self.assertEqual(asset.line_ids[0].date, date(2026, 3, 31))
        self.assertEqual(asset.line_ids[-1].date, date(2030, 2, 28))

    def test_declining_balance_pmk(self):
        """Group 1, 50 %, from July: 6/12 in the first year, rest at the end of the life (PMK 72/2023)."""
        asset = self._asset("2022-07-15", method="degressive", confirm=False)
        asset.fiscal_method = "degressive"
        asset.action_confirm()
        fiscal = self._fiscal(asset)
        self.assertEqual(
            {year: line.amount for year, line in fiscal.items()},
            {2022: 1_200_000, 2023: 1_800_000, 2024: 900_000, 2025: 450_000, 2026: 450_000},
        )
        self.assertEqual(fiscal[2026].closing_value, 0)
        self.assertEqual(sum(asset.line_ids.mapped("amount")), 4_800_000)
        self.assertEqual(asset.line_ids[-1].date, date(2026, 6, 30))
        self.assertFalse(any(line.correction for line in fiscal.values()))
        # every line is due: the cron posts them and closes the asset
        self.env["athera.asset"]._cron_post_due()
        self.assertEqual(asset.state, "closed")
        self.assertEqual(asset.book_value, 0)
        self.assertEqual(self._balance(self.acc_expense, asset.move_ids), 4_800_000)

    def test_building_straight_line_only(self):
        with self.assertRaises(ValidationError):
            self._asset("2026-01-01", fiscal_group="building", fiscal_method="degressive", confirm=False)
        with self.assertRaises(ValidationError):
            self._asset("2026-01-01", fiscal_group="building", fiscal_months=120, confirm=False)
        building = self._asset("2026-01-01", fiscal_group="building", fiscal_months=300, confirm=False)
        self.assertEqual(building.fiscal_method, "linear")

    def test_opening_depreciation(self):
        asset = self._asset(
            "2024-01-01",
            opening_date="2025-12-31",
            opening_depreciation=2_400_000,
            fiscal_opening_depreciation=2_400_000,
        )
        self.assertEqual(len(asset.line_ids), 24)
        self.assertEqual(asset.line_ids[0].date, date(2026, 1, 31))
        self.assertEqual(set(asset.line_ids.mapped("amount")), {100_000})
        self.assertEqual(asset.book_value, 2_400_000)
        self.assertEqual(sorted(self._fiscal(asset)), [2026, 2027])

    def test_post_due_only(self):
        asset = self._asset("2026-10-05")
        asset.with_user(self.user).action_post_due()
        posted = asset.line_ids.filtered("move_id")
        self.assertEqual(posted.mapped("date"), [date(2026, 10, 31), date(2026, 11, 30)])
        self.assertEqual(asset.move_count, 2)
        self.assertEqual(self._balance(self.acc_expense, asset.move_ids), 200_000)
        self.assertEqual(self._balance(self.acc_accum, asset.move_ids), -200_000)
        self.assertEqual(posted.move_id.athera_asset_id, asset)
        self.assertEqual(asset.book_value, 4_600_000)
        with self.assertRaises(UserError):
            posted[0].unlink()

    def test_confirm_needs_accounts(self):
        category = self.category.copy({"name": "No Accounts", "account_expense_id": False})
        asset = self._asset("2026-01-01", confirm=False, category_id=category.id)
        with self.assertRaises(UserError):
            asset.action_confirm()

    def test_from_bill(self):
        self.category.create_from_bill = "draft"
        bill = self.init_invoice("in_invoice", invoice_date="2026-11-03", amounts=[4_800_000], post=False)
        bill.invoice_line_ids.account_id = self.acc_asset
        bill.invoice_line_ids.tax_ids = False
        bill.action_post()
        asset = bill.athera_bill_asset_ids
        self.assertEqual(len(asset), 1)
        self.assertEqual(bill.athera_bill_asset_count, 1)
        self.assertEqual((asset.state, asset.original_value, asset.bill_move_id), ("draft", 4_800_000, bill))
        self.assertEqual(asset.acquisition_date, date(2026, 11, 3))
        self.assertEqual(asset.partner_id, bill.partner_id)
        bill.button_draft()
        self.assertFalse(asset.exists())
        # confirmed category, one posted line: the bill cannot go back to draft
        self.category.create_from_bill = "running"
        bill.action_post()
        asset = bill.athera_bill_asset_ids
        self.assertEqual(asset.state, "running")
        asset.action_post_due()
        with self.assertRaises(UserError):
            bill.button_draft()

    def test_dispose_sale(self):
        asset = self._asset("2026-01-10")
        customer = self.partner_a
        wizard = (
            self.env["athera.asset.dispose"]
            .with_user(self.user)
            .create(
                {
                    "asset_id": asset.id,
                    "date": "2026-12-15",
                    "mode": "sale",
                    "partner_id": customer.id,
                    "price": 4_000_000,
                }
            )
        )
        action = wizard.action_dispose()
        self.assertEqual(asset.state, "disposed")
        self.assertEqual(len(asset.line_ids), 11)  # January–November; no depreciation in the disposal month
        self.assertTrue(all(asset.line_ids.mapped("move_id")))
        self.assertEqual(asset.depreciated_amount, 1_100_000)
        disposal = asset.disposal_move_id
        self.assertEqual(self._balance(self.acc_accum, disposal), 1_100_000)
        self.assertEqual(self._balance(self.acc_disposal, disposal), 3_700_000)
        self.assertEqual(self._balance(self.acc_asset, disposal), -4_800_000)
        invoice = self.env["account.move"].browse(action["res_id"])
        self.assertEqual(asset.sale_invoice_id, invoice)
        self.assertEqual(invoice.state, "draft")
        invoice.action_post()
        self.assertEqual(self._balance(self.acc_disposal, disposal | invoice), -300_000)  # gain = price - book value
        fiscal = self._fiscal(asset)[2026]
        self.assertEqual((fiscal.fiscal_disposal_value, fiscal.commercial_disposal_value), (3_700_000, 3_700_000))
        self.assertEqual(fiscal.closing_value, 0)
        self.assertEqual(fiscal.correction, 0)

    def test_dispose_scrap_fully_depreciated(self):
        asset = self._asset("2021-01-01")
        asset.action_post_due()
        self.assertEqual(asset.state, "closed")
        wizard = self.env["athera.asset.dispose"].create({"asset_id": asset.id, "date": "2026-12-01", "mode": "scrap"})
        wizard.action_dispose()
        self.assertEqual(asset.state, "disposed")
        self.assertEqual(self._balance(self.acc_disposal, asset.disposal_move_id), 0)
        self.assertEqual(self._balance(self.acc_accum, asset.disposal_move_id), 4_800_000)

    def test_capitalise_rebuilds_board_and_fiscal(self):
        asset = self._asset("2025-01-01")
        wizard = (
            self.env["athera.asset.modify"]
            .with_user(self.user)
            .create(
                {
                    "asset_id": asset.id,
                    "date": "2026-12-01",
                    "change_type": "capitalize",
                    "amount": 1_200_000,
                    "account_id": self.acc_clearing.id,
                }
            )
        )
        wizard.action_apply()
        self.assertEqual(asset.value, 6_000_000)
        self.assertEqual(asset.fiscal_value, 6_000_000)
        self.assertEqual(asset.change_count, 1)
        posted = asset.line_ids.filtered("move_id")
        self.assertEqual(len(posted), 23)  # January 2025 – November 2026
        todo = asset.line_ids - posted
        self.assertEqual(todo[0].date, date(2026, 12, 31))
        self.assertEqual(todo[-1].date, date(2028, 12, 31))
        self.assertEqual(sum(todo.mapped("amount")), 3_700_000)
        self.assertEqual(self._balance(self.acc_asset, asset.change_ids.move_id), 1_200_000)
        fiscal = self._fiscal(asset)
        self.assertEqual(fiscal[2026].added_value, 1_200_000)
        self.assertEqual(sum(line.amount for line in fiscal.values()), 6_000_000)
        self.assertFalse(any(line.correction for line in fiscal.values()))

    def test_impairment_commercial_only(self):
        asset = self._asset("2025-01-01")
        self.env["athera.asset.modify"].create(
            {
                "asset_id": asset.id,
                "date": "2026-01-01",
                "change_type": "impair",
                "amount": 600_000,
                "account_id": self.acc_impair.id,
            }
        ).action_apply()
        self.assertEqual(asset.book_value, 4_800_000 - 1_200_000 - 600_000)
        self.assertEqual(asset.fiscal_value, 4_800_000)
        fiscal = self._fiscal(asset)
        self.assertEqual(fiscal[2026].amount, 1_200_000)
        self.assertEqual(fiscal[2026].commercial_amount, 1_000_000)  # 3,000,000 over the 36 months left
        self.assertEqual(fiscal[2026].correction, -200_000)
        with self.assertRaises(UserError):
            self.env["athera.asset.modify"].create(
                {"asset_id": asset.id, "date": "2025-06-01", "change_type": "life", "remaining_months": 10}
            ).action_apply()

    def test_fiscal_correction_other_group(self):
        """Commercial 4 years, fiscal group 2 (8 years): the correction is the difference per year."""
        asset = self._asset("2026-01-01", fiscal_group="g2")
        fiscal = self._fiscal(asset)
        self.assertEqual(fiscal[2026].amount, 600_000)
        self.assertEqual(fiscal[2026].commercial_amount, 1_200_000)
        self.assertEqual(fiscal[2026].correction, 600_000)
        self.assertEqual(max(fiscal), 2033)

    def test_set_draft_manager_only(self):
        asset = self._asset("2026-12-01")
        with self.assertRaises(UserError):
            asset.with_user(self.user).action_set_draft()
        with self.assertRaises(AccessError):  # security audit 2026-12-26: not by RPC write either
            asset.with_user(self.user).write({"state": "draft"})
        asset.with_user(self.manager).action_set_draft()
        self.assertEqual(asset.state, "draft")
        self.assertFalse(asset.line_ids)
        with self.assertRaises(UserError):
            self._asset("2026-01-01").unlink()

    def test_fiscal_categories(self):
        self.env["athera.asset.category"].with_user(self.manager).action_create_fiscal_categories()
        categories = self.env["athera.asset.category"].search([("company_id", "=", self.company.id)])
        months = {c.fiscal_group: c.months for c in categories if c != self.category}
        self.assertEqual(months, {"g2": 96, "g3": 192, "g4": 240, "building": 240, "building_np": 120})

    def test_overview(self):
        self._asset("2026-10-05")
        self._asset("2026-12-01", confirm=False)
        action = self.env["athera.asset.overview"].with_user(self.user).action_open()
        card = self.env["athera.asset.overview"].with_user(self.user).search(action["domain"])
        [figures] = card.overview_figures()
        self.assertEqual(figures["running_count"], 1)
        self.assertEqual(figures["gross_value"], 4_800_000)
        self.assertEqual(figures["due_count"], 2)
        self.assertEqual(figures["depreciation_month"], 100_000)
        card.action_post_due()
        card.invalidate_recordset()
        self.assertEqual(card.due_count, 0)
        self.assertEqual(card.depreciation_year, 200_000)
        self.assertEqual(card.book_value, 4_600_000)

    def test_views_and_menus(self):
        for model, views in [
            ("athera.asset", (*VIEWS, "kanban")),
            ("athera.asset.line", ("list", "pivot", "graph", "search")),
            ("athera.asset.fiscal.line", ("list", "pivot", "graph", "search")),
            ("athera.asset.change", VIEWS),
            ("athera.asset.category", ("list", "form", "search")),
        ]:
            result = self.env[model].with_user(self.user).get_views([(False, v) for v in views])
            self.assertEqual(set(result["views"]), set(views), model)
        self.env["account.move"].with_user(self.user).get_views([(False, "form")])
        menus = self.env["ir.ui.menu"].with_user(self.user)._visible_menu_ids()
        self.assertIn(self.env.ref("athera_asset.menu_asset").id, menus)
        self.assertIn(self.env.ref("athera_asset.menu_asset_fiscal_line").id, menus)
        self.assertNotIn(self.env.ref("athera_asset.menu_asset_category").id, menus)
        manager_menus = self.env["ir.ui.menu"].with_user(self.manager)._visible_menu_ids()
        self.assertIn(self.env.ref("athera_asset.menu_asset_category").id, manager_menus)
        invoicing = new_test_user(self.env, "inv_only", groups="account.group_account_invoice")
        self.assertNotIn(
            self.env.ref("athera_asset.menu_root").id, self.env["ir.ui.menu"].with_user(invoicing)._visible_menu_ids()
        )
