from odoo import api, models
from odoo.exceptions import AccessError, UserError, ValidationError


class StockQuant(models.Model):
    _inherit = "stock.quant"

    # -- helpers --------------------------------------------------------
    @api.model
    def _athera_count_domain(self, location=None):
        domain = [("location_id.usage", "in", ("internal", "transit")), ("company_id", "in", self.env.companies.ids)]
        if location:
            return [
                *domain,
                ("location_id", "child_of", location.id),
                "|",
                ("user_id", "=", self.env.uid),
                ("inventory_quantity_set", "=", True),
            ]
        if self.env.user.has_group("stock.group_stock_manager"):
            return [*domain, "|", ("user_id", "!=", False), ("inventory_quantity_set", "=", True)]
        return [*domain, ("user_id", "=", self.env.uid)]

    @api.model
    def _athera_can_apply(self):
        return self.env.user.has_group("stock.group_stock_manager") or self.env.company.athera_barcode_users_apply

    @api.model
    def _athera_default_location(self):
        warehouse = self.env["stock.warehouse"].search([("company_id", "=", self.env.company.id)], limit=1)
        return warehouse.lot_stock_id

    # -- screen ---------------------------------------------------------
    @api.model
    def athera_barcode_count_data(self, ctx=None):
        ctx = ctx or {}
        location = self.env["stock.location"].browse(ctx.get("location_id")).exists()
        quants = self.search(self._athera_count_domain(location), order="location_id, product_id, id")
        is_manager = self.env.user.has_group("stock.group_stock_manager")
        return {
            "location": location.display_name or "",
            "multi_location": self.env.user.has_group("stock.group_stock_multi_locations"),
            "can_apply": self._athera_can_apply(),
            "show_expected": is_manager,
            "rows": [
                {
                    "id": q.id,
                    "product": q.product_id.display_name,
                    "tracking": q.product_id.tracking or "none",
                    "lot": q.lot_id.name or "",
                    "package": q.package_id.name or "",
                    "location": q.location_id.display_name,
                    "uom": q.uom_id.name,
                    "counted": q.inventory_quantity if q.inventory_quantity_set else None,
                    "expected": q.quantity if is_manager else None,
                    "difference": q.inventory_diff_quantity if (is_manager and q.inventory_quantity_set) else None,
                    "user": q.user_id.name or "",
                }
                for q in quants
            ],
        }

    @api.model
    def athera_barcode_count_scan(self, barcode, ctx=None):
        before = dict(ctx or {})
        ctx = dict(before)
        command = action = None
        try:
            with self.env.cr.savepoint():
                message, action, command = self._athera_count_handle((barcode or "").strip(), ctx)
            ok = True
        except (UserError, ValidationError, AccessError) as error:
            ok, message, ctx = False, error.args[0], before
        return {
            "ok": ok,
            "message": message,
            "ctx": ctx,
            "action": action,
            "command": command,
            "data": self.athera_barcode_count_data(ctx),
        }

    @api.model
    def _athera_count_handle(self, barcode, ctx):
        parsed = self.env["athera.barcode"]._parse(barcode)
        if "command" in parsed:
            if parsed["command"] == "VALIDATE":
                quants = self.search(
                    self._athera_count_domain(self.env["stock.location"].browse(ctx.get("location_id")).exists())
                )
                return (
                    self.env._("Counts applied."),
                    self._athera_apply(quants.filtered("inventory_quantity_set")),
                    None,
                )
            if parsed["command"] in ("MAIN", "CANCEL"):
                return "", None, parsed["command"]
            raise UserError(self.env._("This command is not used in a stock count."))
        if parsed.get("location"):
            location = parsed["location"]
            if location.usage not in ("internal", "transit"):
                raise UserError(self.env._("%s is not a stock location.", location.display_name))
            ctx["location_id"] = location.id
            return self.env._("Location: %s", location.display_name), None, None
        product = parsed.get("product")
        qty = parsed.get("qty") or 1.0
        lot_name = parsed.get("lot_name")
        if product and parsed.get("packaging"):
            qty = parsed["packaging"].uom_id._compute_quantity(qty, product.uom_id)
        if not product and ctx.get("pending_product_id"):
            product = self.env["product.product"].browse(ctx.pop("pending_product_id"))
            qty = ctx.pop("pending_qty", 1.0)
            lot_name = barcode
        elif not product and parsed.get("lots"):
            lot = parsed["lots"][:1]
            product, lot_name = lot.product_id, lot.name
        if parsed.get("package") and not product:
            quants = parsed["package"].quant_ids
            quants.with_context(inventory_mode=True).write({"user_id": self.env.uid})
            return self.env._("Package %s added to the count.", parsed["package"].name), None, None
        if not product:
            raise UserError(self.env._("Unknown barcode: %s", barcode))
        location = self.env["stock.location"].browse(ctx.get("location_id")).exists()
        if not location:
            if self.env.user.has_group("stock.group_stock_multi_locations"):
                raise UserError(self.env._("Scan a location first."))
            location = self._athera_default_location()
        if product.tracking in ("lot", "serial") and not lot_name:
            ctx["pending_product_id"] = product.id
            ctx["pending_qty"] = qty
            return self.env._("Scan the lot/serial number of %s.", product.display_name), None, None
        quant = self._athera_count_quant(product, location, lot_name)
        if product.tracking == "serial":
            if quant.inventory_quantity_set and quant.inventory_quantity >= 1:
                raise UserError(self.env._("Serial number %s is already counted.", lot_name))
            qty = 1.0
        counted = (quant.inventory_quantity if quant.inventory_quantity_set else 0.0) + qty
        quant.with_context(inventory_mode=True).write(
            {"inventory_quantity": counted, "inventory_quantity_set": True, "user_id": self.env.uid}
        )
        ctx["quant_id"] = quant.id
        return self.env._("%(product)s: %(counted)s", product=product.display_name, counted=f"{counted:g}"), None, None

    @api.model
    def _athera_count_quant(self, product, location, lot_name=None):
        lot = self.env["stock.lot"]
        if lot_name:
            lot = lot.search(
                [
                    ("name", "=", lot_name),
                    ("product_id", "=", product.id),
                    ("company_id", "in", [False, location.company_id.id]),
                ],
                limit=1,
            )
            if not lot:
                lot = lot.create({"name": lot_name, "product_id": product.id, "company_id": location.company_id.id})
        quant = self.search(
            [
                ("product_id", "=", product.id),
                ("location_id", "=", location.id),
                ("lot_id", "=", lot.id or False),
                ("package_id", "=", False),
            ],
            limit=1,
        )
        if not quant:
            quant = self.with_context(inventory_mode=True).create(
                {
                    "product_id": product.id,
                    "location_id": location.id,
                    "lot_id": lot.id or False,
                    "inventory_quantity": 0.0,
                }
            )
        return quant

    @api.model
    def athera_barcode_count_location_all(self, location_id):
        """*Count entire location*: every quant of the location joins my count."""
        location = self.env["stock.location"].browse(location_id)
        quants = self.search([("location_id", "child_of", location.id), ("quantity", "!=", 0)])
        quants.with_context(inventory_mode=True).write({"user_id": self.env.uid})
        return self.athera_barcode_count_data({"location_id": location.id})

    @api.model
    def athera_barcode_count_set(self, quant_id, qty, ctx=None):
        if qty < 0:
            raise UserError(self.env._("The quantity cannot be negative."))
        quant = self.browse(quant_id)
        quant.with_context(inventory_mode=True).write(
            {"inventory_quantity": qty, "inventory_quantity_set": True, "user_id": self.env.uid}
        )
        return self.athera_barcode_count_data(ctx)

    @api.model
    def athera_barcode_count_apply(self, quant_ids):
        quants = self.browse(quant_ids).filtered("inventory_quantity_set")
        return self._athera_apply(quants)

    @api.model
    def _athera_apply(self, quants):
        if not self._athera_can_apply():
            raise AccessError(self.env._("Only inventory administrators can apply counts."))
        if not quants:
            raise UserError(self.env._("Nothing counted yet."))
        if not self.env.user.has_group("stock.group_stock_manager"):
            quants = quants.sudo()
        res = quants.with_context(inventory_mode=True).action_apply_inventory()
        return res if isinstance(res, dict) else None

    @api.model
    def athera_action_open_count(self):
        return self.env["athera.barcode"]._client_action({"screen": "count"})
