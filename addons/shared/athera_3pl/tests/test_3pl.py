import io
import json
from datetime import date, datetime, timedelta

import openpyxl

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import HttpCase, new_test_user, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon

NOV = (2026, 11)


@tagged("post_install", "-at_install")
class Test3pl(AccountTestInvoicingCommon, HttpCase):
    @classmethod
    @AccountTestInvoicingCommon.setup_country("id")
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.tz = "Asia/Jakarta"
        cls.env.user.group_ids |= cls.env.ref("stock.group_stock_manager") | cls.env.ref("stock.group_tracking_owner")
        cls.company = cls.env.company
        cls.wh = cls.env["stock.warehouse"].search([("company_id", "=", cls.company.id)], limit=1)
        cls.stock = cls.wh.lot_stock_id
        cls.rack = cls.env["stock.location"].create({"name": "Rak A1", "location_id": cls.stock.id})
        cls.owner_a = cls.env["res.partner"].create({"name": "PT Pemilik A Uji"})
        cls.owner_b = cls.env["res.partner"].create({"name": "PT Pemilik B Uji"})
        cls.item_x = cls.env["product.product"].create(
            {"name": "Barang X Uji", "is_storable": True, "volume": 0.5, "default_code": "X"}
        )
        cls.item_y = cls.env["product.product"].create(
            {"name": "Barang Y Uji", "is_storable": True, "volume": 0.2, "default_code": "Y"}
        )
        service = {"type": "service", "taxes_id": [fields.Command.clear()]}
        cls.svc_storage = cls.env["product.product"].create({"name": "Jasa Simpan Uji", **service})
        cls.svc_in = cls.env["product.product"].create({"name": "Jasa Bongkar Uji", **service})
        cls.svc_out = cls.env["product.product"].create({"name": "Jasa Muat Uji", **service})
        cls.billing = cls.env["athera.3pl.billing"]

    # ------------------------------------------------------------------ helpers
    def _contract(self, owner=None, start="2026-11-01", end=None, basis="pallet_day", rate=5_000, minimum=0, rates=()):
        return self.env["athera.3pl.contract"].create(
            {
                "name": f"KTR-{(owner or self.owner_a).id}-{start}-{basis}",
                "partner_id": (owner or self.owner_a).id,
                "warehouse_id": self.wh.id,
                "date_start": start,
                "date_end": end,
                "storage_basis": basis,
                "storage_rate": rate,
                "storage_product_id": self.svc_storage.id,
                "min_monthly_charge": minimum,
                "handling_rate_ids": [
                    fields.Command.create(
                        {
                            "direction": direction,
                            "basis": base,
                            "rate": amount,
                            "product_id": (self.svc_in if direction == "in" else self.svc_out).id,
                        }
                    )
                    for direction, base, amount in rates
                ],
            }
        )

    def _snapshots(self, contract, start, end, pallets=0, volume=0.0, locations=0):
        day = fields.Date.to_date(start)
        values = []
        while day <= fields.Date.to_date(end):
            values.append(
                {"contract_id": contract.id, "date": day, "pallets": pallets, "volume": volume, "locations": locations}
            )
            day += timedelta(days=1)
        return self.env["athera.3pl.snapshot"].create(values)

    def _package(self, name, parent=None):
        return self.env["stock.package"].create({"name": name, "parent_package_id": parent and parent.id})

    def _transfer(self, kind, owner, items, when):
        """Validated receipt ('in') or delivery ('out') of ``owner``'s goods; items = [(product, qty, package, loc)]."""
        picking_type = self.wh.in_type_id if kind == "in" else self.wh.out_type_id
        src = self.env.ref("stock.stock_location_suppliers") if kind == "in" else self.stock
        dest = self.stock if kind == "in" else self.env.ref("stock.stock_location_customers")
        picking = self.env["stock.picking"].create(
            {
                "picking_type_id": picking_type.id,
                "location_id": src.id,
                "location_dest_id": dest.id,
                "owner_id": owner.id,
                "move_ids": [
                    fields.Command.create(
                        {
                            "product_id": product.id,
                            "product_uom_qty": qty,
                            "location_id": src.id,
                            "location_dest_id": dest.id,
                            "restrict_partner_id": owner.id,
                        }
                    )
                    for product, qty, _package, _loc in items
                ],
            }
        )
        picking.action_confirm()
        picking.action_assign()
        for move, (_product, qty, package, loc) in zip(picking.move_ids, items, strict=True):
            if kind == "in":
                move.move_line_ids.write(
                    {
                        "quantity": qty,
                        "result_package_id": package and package.id,
                        "location_dest_id": (loc or self.stock).id,
                    }
                )
            self.assertEqual(move.quantity, qty)
        picking.move_ids.picked = True
        picking.button_validate()
        self.assertEqual(picking.state, "done")
        picking.move_line_ids.write({"date": when})
        return picking

    def _lines(self, move):
        return [(line.product_id, line.quantity, line.price_unit) for line in move.invoice_line_ids]

    # ------------------------------------------------------------------ contract
    def test_overlap_refused(self):
        self._contract(start="2026-11-01", end="2026-11-30")
        with self.assertRaises(ValidationError):
            self._contract(start="2026-11-30")
        self._contract(start="2026-12-01")  # starts the next day: fine
        self._contract(owner=self.owner_b, start="2026-11-15")  # other customer: fine

    # ------------------------------------------------------------------ snapshot
    def test_snapshot_measures_owner_stock(self):
        contract = self._contract(start="2026-01-01")
        pallet1 = self._package("PLT-1")
        box = self._package("BOX-1", parent=pallet1)
        pallet2 = self._package("PLT-2")
        when = datetime(2026, 11, 2, 3, 0)
        self._transfer("in", self.owner_a, [(self.item_x, 10, box, None), (self.item_y, 4, pallet2, self.rack)], when)
        self._transfer("in", self.owner_b, [(self.item_x, 7, self._package("PLT-B"), None)], when)
        self.env["stock.quant"]._update_available_quantity(self.item_x, self.stock, 5)  # warehouse's own stock

        snapshot = self.env["athera.3pl.snapshot"].take_snapshots("2026-11-02", contract)
        self.assertRecordValues(snapshot, [{"pallets": 2, "volume": 5.8, "locations": 2}])
        again = self.env["athera.3pl.snapshot"].take_snapshots("2026-11-02", contract)
        self.assertEqual(again, snapshot)
        self.assertFalse(self.env["athera.3pl.snapshot"].take_snapshots("2025-12-31", contract))  # before start

    # ------------------------------------------------------------------ storage
    def test_storage_pallet_day_m3_day_location_month(self):
        pallet = self._contract(basis="pallet_day", rate=5_000)
        self._snapshots(pallet, "2026-11-01", "2026-11-30", pallets=2)
        m3 = self._contract(owner=self.owner_b, basis="m3_day", rate=10_000)
        self._snapshots(m3, "2026-11-01", "2026-11-30", volume=1.234)
        other = self.env["res.partner"].create({"name": "PT Pemilik C Uji"})
        loc = self._contract(owner=other, basis="location_month", rate=750_000)
        self._snapshots(loc, "2026-11-01", "2026-11-29", locations=2)
        self._snapshots(loc, "2026-11-30", "2026-11-30", locations=3)

        result = self.billing.run(*NOV)
        self.assertEqual(len(result["created"]), 3)
        moves = {b.contract_id: b.move_id for b in self.billing.search([])}
        self.assertEqual(self._lines(moves[pallet]), [(self.svc_storage, 60, 5_000)])
        self.assertEqual(moves[pallet].amount_untaxed, 300_000)
        self.assertEqual(self._lines(moves[m3]), [(self.svc_storage, 37.02, 10_000)])
        self.assertEqual(moves[m3].amount_untaxed, 370_200)
        self.assertEqual(self._lines(moves[loc]), [(self.svc_storage, 3, 750_000)])
        for move in moves.values():
            self.assertRecordValues(move, [{"state": "draft", "move_type": "out_invoice"}])
        self.assertEqual(moves[pallet].partner_id, self.owner_a)
        self.assertEqual(moves[pallet].invoice_origin, f"3PL {pallet.name} 2026-11")

    def test_minimum_charge_and_mid_month_start(self):
        contract = self._contract(start="2026-11-16", rate=1_000, minimum=100_000)
        self._snapshots(contract, "2026-11-16", "2026-11-30", pallets=1)
        self.billing.run(*NOV)
        move = contract.billing_ids.move_id
        # 15 days of 30: storage 15 pallet-days; minimum 100,000 × 15/30 = 50,000 → shortfall 35,000
        self.assertEqual(self._lines(move), [(self.svc_storage, 15, 1_000), (self.svc_storage, 1, 35_000)])
        self.assertEqual(move.amount_untaxed, 50_000)
        self.assertEqual(contract.billing_ids.date_from, date(2026, 11, 16))

    def test_handling_per_order_line_unit_pallet(self):
        contract = self._contract(
            rate=0,
            rates=[
                ("in", "order", 100),
                ("in", "line", 10),
                ("in", "unit", 1),
                ("in", "pallet", 1_000),
                ("out", "order", 200),
                ("out", "pallet", 2_000),
            ],
        )
        self._snapshots(contract, "2026-11-01", "2026-11-30")
        pallet1 = self._package("PLT-H1")
        box = self._package("BOX-H1", parent=pallet1)
        nov = datetime(2026, 11, 10, 3, 0)
        self._transfer(
            "in", self.owner_a, [(self.item_x, 10, box, None), (self.item_y, 5, self._package("PLT-H2"), None)], nov
        )
        self._transfer("in", self.owner_a, [(self.item_y, 3, None, None)], nov)
        self._transfer("out", self.owner_a, [(self.item_x, 4, None, None)], datetime(2026, 11, 20, 3, 0))
        self._transfer("in", self.owner_b, [(self.item_x, 9, self._package("PLT-HB"), None)], nov)  # other owner
        self._transfer("in", self.owner_a, [(self.item_x, 1, None, None)], datetime(2026, 12, 1, 3, 0))  # December

        self.billing.run(*NOV)
        quantities = {line.price_unit: line.quantity for line in contract.billing_ids.move_id.invoice_line_ids}
        # in: 2 receipts, 3 moves, 18 units, 2 pallets (box counts as its pallet); out: 1 delivery from PLT-H1
        self.assertEqual(quantities, {100: 2, 10: 3, 1: 18, 1_000: 2, 200: 1, 2_000: 1})
        self.assertEqual(contract.billing_ids.move_id.amount_untaxed, 200 + 30 + 18 + 2_000 + 200 + 2_000)

    def test_rerun_skips_and_cancelled_invoice_is_billed_again(self):
        contract = self._contract()
        self._snapshots(contract, "2026-11-01", "2026-11-30", pallets=1)
        first = self.billing.run(*NOV)
        self.assertEqual(len(first["created"]), 1)
        second = self.billing.run(*NOV)
        self.assertEqual((second["created"], len(second["skipped"])), ([], 1))
        self.assertEqual(len(contract.billing_ids), 1)
        contract.billing_ids.move_id.button_cancel()
        third = self.billing.run(*NOV)
        self.assertEqual(len(third["created"]), 1)
        self.assertEqual(contract.billing_ids.move_id.state, "draft")

    def test_missing_snapshot_and_nothing_to_bill(self):
        contract = self._contract()
        self._snapshots(contract, "2026-11-01", "2026-11-29", pallets=1)
        with self.assertRaisesRegex(UserError, "30/11"):
            self.billing.run(*NOV)
        self.assertFalse(contract.billing_ids)
        self._snapshots(contract, "2026-11-30", "2026-11-30")
        empty = self._contract(owner=self.owner_b)
        self._snapshots(empty, "2026-11-01", "2026-11-30")
        result = self.billing.run(*NOV)
        self.assertEqual(result["nothing"], [{"contract": empty.name}])

    def test_detail_xlsx_attached(self):
        contract = self._contract(rates=[("in", "order", 100)])
        self._snapshots(contract, "2026-11-01", "2026-11-30", pallets=1)
        self._transfer("in", self.owner_a, [(self.item_x, 2, None, None)], datetime(2026, 11, 3, 3, 0))
        self.billing.run(*NOV)
        move = contract.billing_ids.move_id
        attachment = self.env["ir.attachment"].search([("res_model", "=", "account.move"), ("res_id", "=", move.id)])
        book = openpyxl.load_workbook(io.BytesIO(attachment.raw.content))
        self.assertEqual(book.sheetnames, ["Ringkasan", "Snapshot harian", "Handling"])
        self.assertEqual(book["Snapshot harian"].max_row, 30 + 1 + 2)
        self.assertEqual(book["Handling"]["F2"].value, 2)

    def test_access(self):
        plain = new_test_user(self.env, "tpl_plain", groups="base.group_user")
        with self.assertRaises(AccessError):
            self.billing.with_user(plain).run(*NOV)
        with self.assertRaises(AccessError):
            self.env["athera.3pl.report"].with_user(plain).stock_statement(self.owner_a.id, "2026-11-01", "2026-11-30")

    # ------------------------------------------------------------------ statement
    def test_stock_statement(self):
        oct_ = datetime(2026, 10, 20, 3, 0)
        self._transfer("in", self.owner_a, [(self.item_x, 5, None, None)], oct_)
        self._transfer(
            "in",
            self.owner_a,
            [(self.item_x, 10, None, None), (self.item_y, 8, None, None)],
            datetime(2026, 11, 5, 3, 0),
        )
        self._transfer("out", self.owner_a, [(self.item_x, 4, None, None)], datetime(2026, 11, 25, 3, 0))
        self._transfer("in", self.owner_b, [(self.item_x, 9, None, None)], datetime(2026, 11, 5, 3, 0))
        # move inside the warehouse: ignored
        quant = self.env["stock.quant"].search(
            [
                ("owner_id", "=", self.owner_a.id),
                ("product_id", "=", self.item_y.id),
                ("location_id", "=", self.stock.id),
            ]
        )
        quant.move_quants(location_dest_id=self.rack, message="putaway")

        values = self.env["athera.3pl.report"].stock_statement(self.owner_a.id, "2026-11-01", "2026-11-30")
        rows = {row["default_code"]: row for row in values["rows"]}
        self.assertEqual(
            {code: (r["opening"], r["qty_in"], r["qty_out"], r["closing"]) for code, r in rows.items()},
            {"X": (5, 10, 4, 11), "Y": (0, 8, 0, 8)},
        )
        for code, product in (("X", self.item_x), ("Y", self.item_y)):
            on_hand = sum(
                self.env["stock.quant"]
                .search(
                    [
                        ("owner_id", "=", self.owner_a.id),
                        ("product_id", "=", product.id),
                        ("location_id.usage", "=", "internal"),
                    ]
                )
                .mapped("quantity")
            )
            self.assertEqual(rows[code]["closing"], on_hand)
        self.assertEqual(values["totals"]["closing"], 19)

        wizard = self.env["athera.3pl.statement.wizard"].create(
            {"partner_id": self.owner_a.id, "date_from": "2026-11-01", "date_to": "2026-11-30"}
        )
        wizard.action_xlsx()
        sheet = openpyxl.load_workbook(io.BytesIO(wizard.file_data.content)).active
        self.assertEqual(sheet["H5"].value, 11)
        action = wizard.action_show()
        html, _type = self.env["ir.actions.report"]._render_qweb_html(
            "athera_3pl.report_statement", wizard.ids, data=action["data"]
        )
        self.assertIn("PT Pemilik A Uji", html.decode())

    def test_json2_api(self):
        contract = self._contract()
        self._snapshots(contract, "2026-11-01", "2026-11-30", pallets=1)
        key = (
            self.env["res.users.apikeys"]
            .with_user(self.env.user)
            ._generate(scope="rpc", name="3pl", expiration_date=datetime.now() + timedelta(hours=1))
        )
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {key}"}
        response = self.url_open(
            "/json/2/athera.3pl.billing/run", data=json.dumps({"year": 2026, "month": 11}), headers=headers
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["created"][0]["amount_untaxed"], 150_000)
        response = self.url_open(
            "/json/2/athera.3pl.report/stock_statement",
            data=json.dumps({"partner_id": self.owner_a.id, "date_from": "2026-11-01", "date_to": "2026-11-30"}),
            headers=headers,
        )
        self.assertEqual(response.status_code, 200, response.text)
