from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import AccessError
from odoo.tests import Form, TransactionCase, new_test_user, tagged
from odoo.tools.barcode import get_barcode_check_digit
from odoo.tools.safe_eval import safe_eval


@tagged("post_install", "-at_install")
class TestStockBarcode(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.nomenclature_id = cls.env.ref("barcodes.default_barcode_nomenclature")
        cls.user = new_test_user(
            cls.env,
            "bc_user",
            groups="stock.group_stock_user,stock.group_stock_multi_locations,stock.group_production_lot,"
            "stock.group_tracking_lot",
            company_id=cls.company.id,
        )
        cls.manager = new_test_user(
            cls.env,
            "bc_manager",
            groups="stock.group_stock_manager,stock.group_stock_multi_locations",
            company_id=cls.company.id,
        )
        cls.warehouse = cls.env["stock.warehouse"].search([("company_id", "=", cls.company.id)], limit=1)
        cls.stock = cls.warehouse.lot_stock_id
        cls.shelf = cls.env["stock.location"].create(
            {"name": "Shelf BC", "location_id": cls.stock.id, "barcode": "LOC-SHELF-BC"}
        )
        cls.other_wh_loc = cls.env["stock.location"].create(
            {
                "name": "Elsewhere BC",
                "location_id": cls.warehouse.view_location_id.id,
                "barcode": "LOC-ELSE-BC",
                "usage": "internal",
            }
        )
        cls.supplier = cls.env.ref("stock.stock_location_suppliers")
        cls.customer = cls.env.ref("stock.stock_location_customers")
        cls.in_type = cls.warehouse.in_type_id
        cls.out_type = cls.warehouse.out_type_id
        cls.int_type = cls.warehouse.int_type_id
        Product = cls.env["product.product"]
        cls.prod_a = Product.create({"name": "BC Product A", "is_storable": True, "barcode": "BC-A-0001"})
        cls.prod_b = Product.create({"name": "BC Product B", "is_storable": True, "barcode": "BC-B-0001"})
        cls.prod_lot = Product.create(
            {"name": "BC Lot Product", "is_storable": True, "tracking": "lot", "barcode": "BC-LOT-0001"}
        )
        cls.prod_sn = Product.create(
            {"name": "BC Serial Product", "is_storable": True, "tracking": "serial", "barcode": "BC-SN-0001"}
        )

    # -- helpers --------------------------------------------------------
    def _picking(self, picking_type, lines, src=None, dest=None, scheduled=None):
        src = src or picking_type.default_location_src_id or self.supplier
        dest = dest or picking_type.default_location_dest_id or self.customer
        vals = {
            "picking_type_id": picking_type.id,
            "location_id": src.id,
            "location_dest_id": dest.id,
            "move_ids": [
                Command.create(
                    {"product_id": p.id, "product_uom_qty": q, "location_id": src.id, "location_dest_id": dest.id}
                )
                for p, q in lines
            ],
        }
        if scheduled:
            vals["scheduled_date"] = scheduled
        picking = self.env["stock.picking"].create(vals)
        picking.action_confirm()
        picking.action_assign()
        return picking.with_user(self.user)

    def _receipt(self, lines):
        return self._picking(self.in_type, lines, self.supplier, self.stock)

    def _scan(self, record, *codes, ctx=None):
        res = {"ctx": ctx or {}}
        for code in codes:
            res = record.athera_barcode_scan(code, res["ctx"])
        return res

    def _lines(self, picking, product):
        return picking.move_line_ids.filtered(lambda ml: ml.product_id == product)

    # -- product scans --------------------------------------------------
    def test_product_scan_counts_on_reserved_line(self):
        picking = self._receipt([(self.prod_a, 5)])
        res = self._scan(picking, "BC-A-0001", "BC-A-0001")
        self.assertTrue(res["ok"], res["message"])
        line = self._lines(picking, self.prod_a)
        self.assertEqual(len(line), 1)
        self.assertEqual(line.athera_qty_scanned, 2)
        self.assertEqual(res["data"]["rows"][0]["scanned"], 2)
        self.assertEqual(res["data"]["rows"][0]["demand"], 5)
        self.assertEqual(line.quantity, 5, "CE quantity untouched until validation")

    def test_unknown_barcode_refused(self):
        picking = self._receipt([(self.prod_a, 1)])
        res = self._scan(picking, "NOPE-404")
        self.assertFalse(res["ok"])
        self.assertIn("NOPE-404", res["message"])

    def test_restrict_products(self):
        picking = self._receipt([(self.prod_a, 1)])
        res = self._scan(picking, "BC-B-0001")
        self.assertTrue(res["ok"], res["message"])
        self.assertEqual(self._lines(picking, self.prod_b).athera_qty_scanned, 1)
        self.in_type.athera_restrict_product = True
        picking2 = self._receipt([(self.prod_a, 1)])
        res = self._scan(picking2, "BC-B-0001")
        self.assertFalse(res["ok"])
        self.assertFalse(self._lines(picking2, self.prod_b))

    def test_packaging_barcode_adds_its_quantity(self):
        units = self.prod_a.uom_id
        pack6 = self.env["uom.uom"].create({"name": "Pack of 6 BC", "relative_factor": 6, "relative_uom_id": units.id})
        self.env["product.uom"].create({"product_id": self.prod_a.id, "uom_id": pack6.id, "barcode": "BC-A-PACK6"})
        picking = self._receipt([(self.prod_a, 12)])
        self._scan(picking, "BC-A-PACK6")
        self.assertEqual(self._lines(picking, self.prod_a).athera_qty_scanned, 6)

    def test_gs1_product_quantity_and_lot(self):
        self.company.nomenclature_id = self.env.ref("barcodes_gs1_nomenclature.default_gs1_nomenclature")
        base = "899123456789"
        ean13 = base + str(get_barcode_check_digit(base + "0"))
        self.prod_lot.barcode = ean13
        picking = self._receipt([(self.prod_lot, 10)])
        res = self._scan(picking, "01" + "0" + ean13 + "30" + "4" + "\x1d" + "10" + "LOTGS1")
        self.assertTrue(res["ok"], res["message"])
        line = self._lines(picking, self.prod_lot)
        self.assertEqual(line.athera_qty_scanned, 4)
        self.assertEqual(line.lot_name, "LOTGS1")

    # -- lots and serials -------------------------------------------------
    def test_receipt_lot_by_name_creates_lot(self):
        self.in_type.athera_require_lot = True
        picking = self._receipt([(self.prod_lot, 3)])
        res = self._scan(picking, "BC-LOT-0001")
        self.assertTrue(res["ok"])
        self.assertEqual(res["ctx"]["pending_product_id"], self.prod_lot.id)
        self.assertEqual(self._lines(picking, self.prod_lot).athera_qty_scanned, 0, "waits for the lot")
        res = self._scan(picking, "LOT-NEW-1", ctx=res["ctx"])
        self.assertTrue(res["ok"], res["message"])
        line = self._lines(picking, self.prod_lot)
        self.assertEqual((line.lot_name, line.athera_qty_scanned), ("LOT-NEW-1", 1))
        res = self._scan(picking, "BC-LOT-0001", "LOT-NEW-1", "BC-LOT-0001", "LOT-NEW-1", ctx=res["ctx"])
        res = self._scan(picking, "ATH.VALIDATE", ctx=res["ctx"])
        self.assertTrue(res["ok"], res["message"])
        self.assertEqual(picking.state, "done")
        lot = self.env["stock.lot"].search([("name", "=", "LOT-NEW-1"), ("product_id", "=", self.prod_lot.id)])
        self.assertEqual(self.prod_lot.with_context(lot_id=lot.id, location=self.stock.id).qty_available, 3)

    def test_serial_scanned_twice_refused(self):
        self.in_type.athera_require_lot = True
        picking = self._receipt([(self.prod_sn, 2)])
        res = self._scan(picking, "BC-SN-0001", "SN-0001")
        self.assertTrue(res["ok"], res["message"])
        res = self._scan(picking, "BC-SN-0001", "SN-0001", ctx=res["ctx"])
        self.assertFalse(res["ok"])
        res = self._scan(picking, "BC-SN-0001", "SN-0002", ctx=res["ctx"])
        self.assertTrue(res["ok"], res["message"])
        lines = self._lines(picking, self.prod_sn)
        self.assertEqual(sorted(lines.mapped("lot_name")), ["SN-0001", "SN-0002"])
        self.assertEqual(lines.mapped("athera_qty_scanned"), [1, 1])

    def test_receipt_asks_lot_even_without_lot_rule(self):
        picking = self._receipt([(self.prod_lot, 2)])
        res = self._scan(picking, "BC-LOT-0001")
        self.assertEqual(res["ctx"]["pending_product_id"], self.prod_lot.id)
        res = self._scan(picking, "LOT-R-1", ctx=res["ctx"])
        self.assertEqual(self._lines(picking, self.prod_lot).lot_name, "LOT-R-1")

    def test_delivery_counts_on_reserved_lot_without_lot_rule(self):
        lot = self.env["stock.lot"].create({"name": "LOT-OUT-1", "product_id": self.prod_lot.id})
        self.env["stock.quant"]._update_available_quantity(self.prod_lot, self.stock, 5, lot_id=lot)
        picking = self._picking(self.out_type, [(self.prod_lot, 2)], self.stock, self.customer)
        res = self._scan(picking, "BC-LOT-0001")
        self.assertNotIn("pending_product_id", res["ctx"])
        line = self._lines(picking, self.prod_lot)
        self.assertEqual((line.lot_id, line.athera_qty_scanned), (lot, 1))
        res = self._scan(picking, "LOT-OUT-1", ctx=res["ctx"])
        self.assertTrue(res["ok"], res["message"])
        self.assertEqual(line.athera_qty_scanned, 2, "scanning the lot alone adds one of its product")

    # -- locations ------------------------------------------------------
    def test_source_location_scan(self):
        self.env["stock.quant"]._update_available_quantity(self.prod_a, self.shelf, 5)
        picking = self._picking(self.out_type, [(self.prod_a, 2)], self.stock, self.customer)
        res = self._scan(picking, "LOC-SHELF-BC")
        self.assertTrue(res["ok"], res["message"])
        self.assertEqual(res["ctx"]["location_id"], self.shelf.id)
        res = self._scan(picking, "LOC-ELSE-BC", ctx=res["ctx"])
        self.assertFalse(res["ok"], "location outside the operation")
        res = self._scan(picking, "BC-A-0001", ctx=res["ctx"])
        self.assertEqual(self._lines(picking, self.prod_a).athera_qty_scanned, 1)

    def test_mandatory_source_location(self):
        self.out_type.athera_scan_source = "mandatory"
        self.env["stock.quant"]._update_available_quantity(self.prod_a, self.shelf, 5)
        picking = self._picking(self.out_type, [(self.prod_a, 2)], self.stock, self.customer)
        self.assertFalse(self._scan(picking, "BC-A-0001")["ok"])
        self.assertTrue(self._scan(picking, "LOC-SHELF-BC", "BC-A-0001")["ok"])

    def test_destination_location_scan_and_mandatory_rule(self):
        self.in_type.athera_scan_dest = "mandatory"
        picking = self._receipt([(self.prod_a, 2), (self.prod_b, 1)])
        res = self._scan(picking, "BC-A-0001", "BC-A-0001", "BC-B-0001")
        res = self._scan(picking, "ATH.VALIDATE", ctx=res["ctx"])
        self.assertFalse(res["ok"], "destination not scanned")
        res = self._scan(picking, "LOC-SHELF-BC", ctx=res["ctx"])
        self.assertTrue(res["ok"], res["message"])
        self.assertEqual(picking.move_line_ids.location_dest_id, self.shelf)
        self.assertTrue(all(picking.move_line_ids.mapped("athera_dest_scanned")))
        res = self._scan(picking, "ATH.VALIDATE", ctx=res["ctx"])
        self.assertTrue(res["ok"], res["message"])
        self.assertEqual(self.prod_a.with_context(location=self.shelf.id).qty_available, 2)

    def test_internal_transfer_destination(self):
        self.env["stock.quant"]._update_available_quantity(self.prod_a, self.stock, 3)
        picking = self._picking(self.int_type, [(self.prod_a, 3)], self.stock, self.stock)
        res = self._scan(picking, "BC-A-0001", "BC-A-0001", "BC-A-0001", "LOC-SHELF-BC")
        self.assertTrue(res["ok"], res["message"])
        self.assertEqual(self._lines(picking, self.prod_a).location_dest_id, self.shelf)

    # -- packages -------------------------------------------------------
    def test_package_scan_takes_whole_package(self):
        package = self.env["stock.package"].create({"name": "PACK-BC-1"})
        self.env["stock.quant"]._update_available_quantity(self.prod_a, self.stock, 4, package_id=package)
        picking = self._picking(self.out_type, [(self.prod_a, 4)], self.stock, self.customer)
        self.assertEqual(self._lines(picking, self.prod_a).package_id, package)
        res = self._scan(picking, "PACK-BC-1")
        self.assertTrue(res["ok"], res["message"])
        line = self._lines(picking, self.prod_a)
        self.assertEqual((line.athera_qty_scanned, line.result_package_id), (4, package))

    def test_put_in_pack(self):
        picking = self._receipt([(self.prod_a, 2)])
        res = self._scan(picking, "BC-A-0001", "ATH.PACK")
        self.assertTrue(res["ok"], res["message"])
        self.assertTrue(self._lines(picking, self.prod_a).result_package_id)
        self.assertFalse(self._scan(picking, "ATH.PACK")["ok"], "nothing left to pack")

    # -- validation -------------------------------------------------------
    def test_nothing_scanned_refused(self):
        picking = self._receipt([(self.prod_a, 2)])
        res = self._scan(picking, "ATH.VALIDATE")
        self.assertFalse(res["ok"])
        self.assertEqual(picking.state, "assigned")

    def test_full_scan_rule(self):
        self.in_type.athera_full_scan = True
        picking = self._receipt([(self.prod_a, 3)])
        res = self._scan(picking, "BC-A-0001", "ATH.VALIDATE")
        self.assertFalse(res["ok"])
        self.assertFalse(self._scan(picking, "ATH.FILL", ctx={"line_id": picking.move_line_ids.id})["ok"])
        res = self._scan(picking, "BC-A-0001", "BC-A-0001", "ATH.VALIDATE")
        self.assertTrue(res["ok"], res["message"])
        self.assertEqual(picking.state, "done")

    def test_validate_partial_creates_backorder_and_flags_scan(self):
        picking = self._receipt([(self.prod_a, 5), (self.prod_b, 2)])
        res = self._scan(picking, "BC-A-0001", "BC-A-0001", "ATH.VALIDATE")
        self.assertTrue(res["ok"], res["message"])
        action = res["action"]
        self.assertEqual(action["res_model"], "stock.backorder.confirmation")
        wizard = Form(self.env[action["res_model"]].with_user(self.user).with_context(action["context"])).save()
        wizard.process()
        self.assertEqual(picking.state, "done")
        self.assertEqual(self._lines(picking, self.prod_a).quantity, 2)
        backorder = picking.backorder_ids
        self.assertEqual(sorted(backorder.move_ids.mapped("product_uom_qty")), [2, 3])
        self.assertTrue(picking.athera_scan_validated)
        self.assertEqual(picking.athera_scan_user_id, self.user)
        self.assertTrue(picking.athera_scan_date)
        self.assertFalse(backorder.athera_scan_validated)

    def test_fill_and_set_quantity(self):
        picking = self._receipt([(self.prod_a, 5)])
        line = picking.move_line_ids
        picking.athera_barcode_fill(line.id)
        self.assertEqual(line.athera_qty_scanned, 5)
        picking.athera_barcode_set_qty(line.id, 7)
        self.assertEqual(line.athera_qty_scanned, 7)
        res = self._scan(picking, "ATH.VALIDATE")
        self.assertTrue(res["ok"], res["message"])
        self.assertEqual(picking.move_ids.quantity, 7)

    def test_commands(self):
        picking = self._receipt([(self.prod_a, 1)])
        for command in ("CANCEL", "MAIN", "SCRAP", "PRINT"):
            res = self._scan(picking, f"ATH.{command}")
            self.assertEqual((res["ok"], res["command"]), (True, command))
        self.assertFalse(self._scan(picking, "ATH.WHATEVER")["ok"])
        self.assertFalse(self._scan(picking, "ATH.FILL")["ok"], "no line yet")

    def test_done_picking_refuses_scans(self):
        picking = self._receipt([(self.prod_a, 1)])
        self._scan(picking, "BC-A-0001", "ATH.VALIDATE")
        self.assertFalse(self._scan(picking, "BC-A-0001")["ok"])

    # -- batch ------------------------------------------------------------
    def test_batch_scans_earliest_picking_first(self):
        self.env["stock.quant"]._update_available_quantity(self.prod_a, self.stock, 10)
        now = fields.Datetime.now()
        late = self._picking(self.out_type, [(self.prod_a, 2)], self.stock, self.customer, now + timedelta(days=2))
        early = self._picking(self.out_type, [(self.prod_a, 1)], self.stock, self.customer, now + timedelta(days=1))
        batch = self.env["stock.picking.batch"].create(
            {"picking_ids": [Command.set((late | early).ids)], "picking_type_id": self.out_type.id}
        )
        batch.action_confirm()
        batch = batch.with_user(self.user)
        res = self._scan(batch, "BC-A-0001")
        self.assertTrue(res["ok"], res["message"])
        self.assertEqual(self._lines(early, self.prod_a).athera_qty_scanned, 1)
        self.assertFalse(self._scan(batch, "BC-B-0001")["ok"], "product not in the batch")
        res = self._scan(batch, "BC-A-0001", "BC-A-0001", ctx=res["ctx"])
        self.assertEqual(self._lines(late, self.prod_a).athera_qty_scanned, 2)
        res = self._scan(batch, "ATH.VALIDATE", ctx=res["ctx"])
        self.assertTrue(res["ok"], res["message"])
        self.assertEqual(batch.state, "done")
        self.assertTrue(all((late | early).mapped("athera_scan_validated")))

    # -- stock count --------------------------------------------------------
    def test_count_flow_and_apply_rights(self):
        Quant = self.env["stock.quant"]
        Quant._update_available_quantity(self.prod_a, self.shelf, 5)
        res = Quant.with_user(self.user).athera_barcode_count_scan("BC-A-0001", {})
        self.assertFalse(res["ok"], "location first for multi-location users")
        res = Quant.with_user(self.user).athera_barcode_count_scan("LOC-SHELF-BC", {})
        ctx = res["ctx"]
        for _i in range(3):
            res = Quant.with_user(self.user).athera_barcode_count_scan("BC-A-0001", ctx)
            self.assertTrue(res["ok"], res["message"])
            ctx = res["ctx"]
        quant = Quant.search([("product_id", "=", self.prod_a.id), ("location_id", "=", self.shelf.id)])
        self.assertEqual((quant.inventory_quantity, quant.inventory_quantity_set, quant.user_id), (3, True, self.user))
        self.assertEqual([r["counted"] for r in res["data"]["rows"]], [3])
        self.assertIsNone(res["data"]["rows"][0]["expected"], "users do not see the system quantity")
        with self.assertRaises(AccessError):
            Quant.with_user(self.user).athera_barcode_count_apply(quant.ids)
        res = Quant.with_user(self.user).athera_barcode_count_scan("ATH.VALIDATE", ctx)
        self.assertFalse(res["ok"])
        self.company.athera_barcode_users_apply = True
        Quant.with_user(self.user).athera_barcode_count_apply(quant.ids)
        self.assertEqual(quant.quantity, 3)

    def test_count_manager_applies_and_sees_expected(self):
        Quant = self.env["stock.quant"]
        Quant._update_available_quantity(self.prod_b, self.shelf, 2)
        res = Quant.with_user(self.manager).athera_barcode_count_scan("LOC-SHELF-BC", {})
        res = Quant.with_user(self.manager).athera_barcode_count_scan("BC-B-0001", res["ctx"])
        self.assertEqual(res["data"]["rows"][0]["expected"], 2)
        res = Quant.with_user(self.manager).athera_barcode_count_scan("ATH.VALIDATE", res["ctx"])
        self.assertTrue(res["ok"], res["message"])
        self.assertEqual(self.prod_b.with_context(location=self.shelf.id).qty_available, 1)

    def test_count_lot_and_entire_location(self):
        Quant = self.env["stock.quant"].with_user(self.user)
        self.env["stock.quant"]._update_available_quantity(self.prod_a, self.shelf, 5)
        self.env["stock.quant"]._update_available_quantity(self.prod_b, self.shelf, 1)
        data = Quant.athera_barcode_count_location_all(self.shelf.id)
        self.assertEqual(len(data["rows"]), 2)
        res = Quant.athera_barcode_count_scan("LOC-SHELF-BC", {})
        res = Quant.athera_barcode_count_scan("BC-LOT-0001", res["ctx"])
        self.assertEqual(res["ctx"]["pending_product_id"], self.prod_lot.id)
        res = Quant.athera_barcode_count_scan("LOT-COUNT-1", res["ctx"])
        self.assertTrue(res["ok"], res["message"])
        quant = self.env["stock.quant"].search(
            [("product_id", "=", self.prod_lot.id), ("location_id", "=", self.shelf.id)]
        )
        self.assertEqual((quant.lot_id.name, quant.inventory_quantity), ("LOT-COUNT-1", 1))
        Quant.athera_barcode_count_set(quant.id, 4)
        self.assertEqual(quant.inventory_quantity, 4)

    # -- isolation, lookup, figures, views ---------------------------------
    def test_other_company_records_are_unknown(self):
        other = self.env["res.company"].create({"name": "Other Co BC"})
        self.env["product.product"].create(
            {"name": "Other BC", "is_storable": True, "barcode": "BC-OTHER-1", "company_id": other.id}
        )
        other_wh = self.env["stock.warehouse"].search([("company_id", "=", other.id)], limit=1)
        other_wh.lot_stock_id.barcode = "LOC-OTHER-BC"
        picking = self._receipt([(self.prod_a, 1)])
        self.assertFalse(self._scan(picking, "BC-OTHER-1")["ok"])
        self.assertFalse(self._scan(picking, "LOC-OTHER-BC")["ok"])

    def test_open_document(self):
        picking = self._receipt([(self.prod_a, 1)])
        Barcode = self.env["athera.barcode"].with_user(self.user)
        self.assertEqual(Barcode.open_document(picking.name), {"ok": True, "screen": "picking", "id": picking.id})
        self.in_type.barcode = "OP-IN-BC"
        self.assertEqual(Barcode.open_document("OP-IN-BC")["type_id"], self.in_type.id)
        self.assertEqual(Barcode.open_document("LOC-SHELF-BC")["screen"], "count")
        self.assertFalse(Barcode.open_document("???")["ok"])
        listing = Barcode.get_type_pickings(self.in_type.id)
        self.assertIn(picking.name, [p["name"] for p in listing["pickings"]])

    def test_main_data_and_overview_figures(self):
        picking = self._receipt([(self.prod_a, 1)])
        data = self.env["athera.barcode"].with_user(self.user).get_main_data()
        self.assertIn(self.in_type.id, [t["id"] for t in data["types"]])
        self._scan(picking, "BC-A-0001", "ATH.VALIDATE")
        figures = self.env["athera.barcode"].overview_figures(self.company.id)
        self.assertGreaterEqual(figures["scanned_today"], 1)
        self.assertGreater(figures["scanned_share_month"], 0)

    def test_scan_rule_defaults_per_operation_type(self):
        self.assertEqual((self.in_type.athera_scan_source, self.in_type.athera_scan_dest), ("no", "optional"))
        self.assertEqual((self.out_type.athera_scan_source, self.out_type.athera_scan_dest), ("optional", "no"))
        self.assertEqual((self.int_type.athera_scan_source, self.int_type.athera_scan_dest), ("optional", "optional"))

    def test_views_menus_and_reports(self):
        for model, views in (
            ("stock.picking", ("list", "form", "search", "pivot", "graph")),
            ("stock.picking.type", ("form",)),
            ("stock.picking.batch", ("form",)),
        ):
            for view in views:
                self.env[model].with_user(self.manager).get_view(view_type=view)
        self.env["res.config.settings"].get_view(view_type="form")
        visible = self.env["ir.ui.menu"].with_user(self.user)._visible_menu_ids()
        self.assertIn(self.env.ref("athera_stock_barcode.menu_root").id, visible)
        self.assertNotIn(self.env.ref("athera_stock_barcode.menu_config").id, visible)
        action = self.env.ref("athera_stock_barcode.action_scanned_transfers")
        self.env[action.res_model].with_user(self.manager).search(safe_eval(action.domain))
        html, _ = self.env["ir.actions.report"]._render_qweb_html(
            "athera_stock_barcode.action_report_command_sheet", self.company.ids
        )
        self.assertIn(b"ATH.VALIDATE", html)
        html, _ = self.env["ir.actions.report"]._render_qweb_html(
            "athera_stock_barcode.action_report_picking_type_barcodes", self.in_type.ids
        )
        self.assertIn(self.in_type.name.encode(), html)
        picking = self._receipt([(self.prod_a, 1)])
        self.assertEqual(picking.action_athera_open_barcode()["tag"], "athera_stock_barcode.main")
