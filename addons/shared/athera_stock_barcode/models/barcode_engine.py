from odoo import fields, models
from odoo.exceptions import UserError, ValidationError


class AtheraBarcodeMixin(models.AbstractModel):
    """Scan logic shared by the transfer screen (stock.picking) and the batch screen
    (stock.picking.batch). Scanned quantities live on ``stock.move.line.athera_qty_scanned``
    until validation writes them into the CE ``quantity`` / ``picked`` fields.

    The screen keeps a small state dict (``ctx``) between scans:
    ``location_id`` (scanned source), ``line_id`` (last line), ``pending_dest`` (lines scanned
    since the last destination scan), ``pending_product_id`` / ``pending_qty`` (waiting for a lot).
    """

    _name = "athera.barcode.mixin"
    _description = "Barcode Scan Logic"

    # -- to implement -------------------------------------------------
    def _athera_bc_pickings(self):
        raise NotImplementedError

    def _athera_bc_type(self):
        raise NotImplementedError

    def _athera_bc_done(self):
        raise NotImplementedError

    # -- helpers --------------------------------------------------------
    def _athera_bc_moves(self):
        return self._athera_bc_pickings().move_ids.filtered(lambda m: m.state not in ("done", "cancel"))

    def _athera_bc_lines(self):
        return self._athera_bc_pickings().move_line_ids.sorted(
            lambda ml: (ml.picking_id.scheduled_date or fields.Datetime.now(), ml.picking_id.id, ml.id)
        )

    @staticmethod
    def _athera_bc_inside(location, parent):
        return bool(location and parent) and (location.parent_path or "").startswith(parent.parent_path or "")

    def _athera_bc_uses_lots(self):
        picking_type = self._athera_bc_type()
        return picking_type.use_create_lots or picking_type.use_existing_lots

    # -- data for the screen -----------------------------------------
    def athera_barcode_data(self):
        self.ensure_one()
        pickings = self._athera_bc_pickings()
        picking_type = self._athera_bc_type()
        colours = {p.id: i % 8 for i, p in enumerate(pickings.sorted(lambda p: (p.scheduled_date, p.id)))}
        rows = []
        for ml in self._athera_bc_lines():
            rows.append(
                {
                    "id": ml.id,
                    "move_id": ml.move_id.id,
                    "picking": ml.picking_id.name,
                    "colour": colours.get(ml.picking_id.id, 0),
                    "product_id": ml.product_id.id,
                    "product": ml.product_id.display_name,
                    "barcode": ml.product_id.barcode or "",
                    "tracking": ml.product_id.tracking or "none",
                    "uom": ml.uom_id.name,
                    "lot": ml.lot_id.name or ml.lot_name or "",
                    "location": ml.location_id.display_name,
                    "location_dest": ml.location_dest_id.display_name,
                    "package": ml.package_id.name or "",
                    "result_package": ml.result_package_id.name or "",
                    "demand": ml.quantity,
                    "scanned": ml.athera_qty_scanned,
                    "dest_scanned": ml.athera_dest_scanned,
                }
            )
        for move in self._athera_bc_moves().filtered(lambda m: not m.move_line_ids):
            rows.append(
                {
                    "id": False,
                    "move_id": move.id,
                    "picking": move.picking_id.name,
                    "colour": colours.get(move.picking_id.id, 0),
                    "product_id": move.product_id.id,
                    "product": move.product_id.display_name,
                    "barcode": move.product_id.barcode or "",
                    "tracking": move.product_id.tracking or "none",
                    "uom": move.uom_id.name,
                    "lot": "",
                    "location": move.location_id.display_name,
                    "location_dest": move.location_dest_id.display_name,
                    "package": "",
                    "result_package": "",
                    "demand": move.product_uom_qty,
                    "scanned": 0.0,
                    "dest_scanned": False,
                }
            )
        state = self.state
        return {
            "model": self._name,
            "id": self.id,
            "name": self.name,
            "state": state,
            "done": state in ("done", "cancel"),
            "partner": ", ".join(pickings.partner_id.mapped("display_name")),
            "type": picking_type.display_name or "",
            "code": picking_type.code or "",
            "source": ", ".join(pickings.location_id.mapped("display_name")),
            "dest": ", ".join(pickings.location_dest_id.mapped("display_name")),
            "rules": {
                "source": picking_type.athera_scan_source or "no",
                "dest": picking_type.athera_scan_dest or "no",
                "restrict": picking_type.athera_restrict_product,
                "full_scan": picking_type.athera_full_scan,
                "require_lot": picking_type.athera_require_lot,
                "show_lots": picking_type.athera_show_reserved_lots,
            },
            "rows": rows,
        }

    # -- entry points ---------------------------------------------------
    def athera_barcode_scan(self, barcode, ctx=None):
        """One scan. Never raises for a refused scan: returns ok False + message (error sound)."""
        self.ensure_one()
        before = dict(ctx or {})
        ctx = dict(before)
        action = command = None
        try:
            with self.env.cr.savepoint():
                message, action, command = self._athera_bc_handle((barcode or "").strip(), ctx)
            ok = True
        except (UserError, ValidationError) as error:
            ok, message, ctx = False, error.args[0], before
        return {
            "ok": ok,
            "message": message,
            "ctx": ctx,
            "action": action,
            "command": command,
            "data": self.athera_barcode_data(),
        }

    def athera_barcode_set_qty(self, line_id, qty):
        self.ensure_one()
        line = self._athera_bc_line(line_id)
        if qty < 0:
            raise UserError(self.env._("The quantity cannot be negative."))
        line.athera_qty_scanned = qty
        return self.athera_barcode_data()

    def athera_barcode_fill(self, line_id):
        self.ensure_one()
        if self._athera_bc_type().athera_full_scan:
            raise UserError(self.env._("Every line must be scanned for this operation type."))
        line = self._athera_bc_line(line_id)
        line.athera_qty_scanned = max(line.athera_qty_scanned, line.quantity)
        return self.athera_barcode_data()

    def athera_barcode_add_product(self, product_id, ctx=None):
        """*Add product* button: same as scanning the product (rules apply)."""
        self.ensure_one()
        product = self.env["product.product"].browse(product_id).exists()
        if not product:
            raise UserError(self.env._("Choose a product."))
        ctx = dict(ctx or {})
        message = self._athera_bc_on_product(product, 1.0, None, None, ctx)
        return {"ok": True, "message": message, "ctx": ctx, "data": self.athera_barcode_data()}

    def _athera_bc_line(self, line_id):
        line = self._athera_bc_pickings().move_line_ids.filtered(lambda ml: ml.id == line_id)
        if not line:
            raise UserError(self.env._("This line is not in the document."))
        return line

    # -- dispatch -------------------------------------------------------
    def _athera_bc_handle(self, barcode, ctx):
        if self.state in ("done", "cancel"):
            raise UserError(self.env._("%s is already done or cancelled.", self.name))
        company = self._athera_bc_pickings().company_id[:1] or self.env.company
        parsed = self.env["athera.barcode"]._parse(barcode, company)
        if "command" in parsed:
            return self._athera_bc_command(parsed["command"], ctx)
        pending = ctx.get("pending_product_id")
        if parsed.get("product"):
            qty = parsed.get("qty") or 1.0
            packaging = parsed.get("packaging")
            if packaging:
                qty = packaging.uom_id._compute_quantity(qty, parsed["product"].uom_id)
            message = self._athera_bc_on_product(
                parsed["product"], qty, parsed.get("lot_name"), parsed.get("expiry"), ctx
            )
            return message, None, None
        if parsed.get("location"):
            return self._athera_bc_on_location(parsed["location"], ctx), None, None
        if parsed.get("package"):
            return self._athera_bc_on_package(parsed["package"], ctx), None, None
        if pending:
            product = self.env["product.product"].browse(pending)
            qty = ctx.pop("pending_qty", 1.0)
            ctx.pop("pending_product_id")
            return self._athera_bc_on_product(product, qty, barcode, None, ctx), None, None
        lots = parsed.get("lots")
        if lots:
            lot = lots.filtered(lambda lot: lot.product_id in self._athera_bc_moves().product_id)[:1]
            if lot:
                return self._athera_bc_on_product(lot.product_id, 1.0, lot.name, None, ctx), None, None
        raise UserError(self.env._("Unknown barcode: %s", barcode))

    def _athera_bc_command(self, command, ctx):
        if command == "VALIDATE":
            return self.env._("Validated."), self._athera_bc_validate(), None
        if command == "FILL":
            if not ctx.get("line_id"):
                raise UserError(self.env._("Scan a product first."))
            self.athera_barcode_fill(ctx["line_id"])
            return self.env._("Line filled."), None, None
        if command == "PACK":
            return self._athera_bc_put_in_pack(), None, None
        if command in ("CANCEL", "MAIN", "SCRAP", "PRINT"):
            return "", None, command
        raise UserError(self.env._("Unknown command: %s", command))

    # -- product / lot --------------------------------------------------
    def _athera_bc_on_product(self, product, qty, lot_name, expiry, ctx):
        picking_type = self._athera_bc_type()
        code = picking_type.code
        if picking_type.athera_scan_source == "mandatory" and code != "incoming" and not ctx.get("location_id"):
            raise UserError(self.env._("Scan the source location first."))
        moves = self._athera_bc_moves()
        if product not in moves.product_id and (
            picking_type.athera_restrict_product or self._name == "stock.picking.batch"
        ):
            raise UserError(self.env._("%s is not in this document.", product.display_name))
        wants_lot = picking_type.use_create_lots or picking_type.athera_require_lot
        if product.tracking in ("lot", "serial") and not lot_name and wants_lot and self._athera_bc_uses_lots():
            ctx["pending_product_id"] = product.id
            ctx["pending_qty"] = qty
            return self.env._("Scan the lot/serial number of %s.", product.display_name)
        if product.tracking == "serial":
            qty = 1.0
        line = self._athera_bc_find_line(product, lot_name, ctx)
        if lot_name and expiry and "expiration_date" in line._fields and not line.lot_id:
            line.expiration_date = expiry
        line.athera_qty_scanned += qty
        ctx["line_id"] = line.id
        if picking_type.athera_scan_dest != "no":
            ctx["pending_dest"] = [*ctx.get("pending_dest", []), line.id]
        return self.env._(
            "%(product)s: %(scanned)s / %(demand)s",
            product=product.display_name,
            scanned=f"{line.athera_qty_scanned:g}",
            demand=f"{line.quantity:g}",
        )

    def _athera_bc_find_line(self, product, lot_name, ctx):
        lines = self._athera_bc_lines().filtered(lambda ml: ml.product_id == product)
        location = self.env["stock.location"].browse(ctx.get("location_id"))
        if location:
            lines = lines.filtered(lambda ml: self._athera_bc_inside(ml.location_id, location))
        if lot_name:
            same = lines.filtered(lambda ml: (ml.lot_id.name or ml.lot_name) == lot_name)
            if product.tracking == "serial":
                if same.filtered("athera_qty_scanned"):
                    raise UserError(self.env._("Serial number %s is already scanned.", lot_name))
                if same:
                    return same[0]
                free = lines.filtered(lambda ml: not ml.lot_id and not ml.lot_name and not ml.athera_qty_scanned)
                if free:
                    return self._athera_bc_take_serial(free[0], lot_name)
                return self._athera_bc_new_line(product, ctx, lot_name)
            if same:
                return self._athera_bc_first_open(same)
            free = lines.filtered(lambda ml: not ml.lot_id and not ml.lot_name)
            if free:
                line = self._athera_bc_first_open(free)
                self._athera_bc_set_lot(line, lot_name)
                return line
            return self._athera_bc_new_line(product, ctx, lot_name)
        if product.tracking == "serial":
            free = lines.filtered(lambda ml: ml.athera_qty_scanned < 1)
            return free[0] if free else self._athera_bc_new_line(product, ctx)
        if lines:
            return self._athera_bc_first_open(lines)
        return self._athera_bc_new_line(product, ctx)

    @staticmethod
    def _athera_bc_first_open(lines):
        open_lines = lines.filtered(lambda ml: ml.athera_qty_scanned < ml.quantity)
        return open_lines[0] if open_lines else lines[-1]

    def _athera_bc_set_lot(self, line, lot_name):
        picking_type = self._athera_bc_type()
        lot = self.env["stock.lot"].search(
            [
                ("name", "=", lot_name),
                ("product_id", "=", line.product_id.id),
                ("company_id", "in", [False, line.company_id.id]),
            ],
            limit=1,
        )
        if lot:
            line.lot_id = lot
        elif picking_type.use_create_lots:
            line.lot_name = lot_name
        else:
            raise UserError(
                self.env._(
                    "Lot/serial %(lot)s does not exist for %(product)s.",
                    lot=lot_name,
                    product=line.product_id.display_name,
                )
            )

    def _athera_bc_take_serial(self, line, lot_name):
        """A serial goes on its own line of quantity 1 (receipt lines carry the whole demand)."""
        if line.quantity > 1:
            line.quantity -= 1
            line = line.copy(
                {"quantity": 1, "athera_qty_scanned": 0, "move_id": line.move_id.id, "picking_id": line.picking_id.id}
            )
        self._athera_bc_set_lot(line, lot_name)
        return line

    def _athera_bc_new_line(self, product, ctx, lot_name=None):
        moves = self._athera_bc_moves().filtered(lambda m: m.product_id == product)
        move = moves.sorted(lambda m: (m.picking_id.scheduled_date, m.id))[:1]
        picking = (
            move.picking_id or self._athera_bc_pickings().filtered(lambda p: p.state not in ("done", "cancel"))[:1]
        )
        location = self.env["stock.location"].browse(ctx.get("location_id")) or move.location_id or picking.location_id
        line = self.env["stock.move.line"].create(
            {
                "picking_id": picking.id,
                "move_id": move.id or False,
                "product_id": product.id,
                "uom_id": (move.uom_id or product.uom_id).id,
                "quantity": 0.0,
                "location_id": location.id,
                "location_dest_id": (move.location_dest_id or picking.location_dest_id).id,
                "company_id": picking.company_id.id,
            }
        )
        if lot_name:
            self._athera_bc_set_lot(line, lot_name)
        return line

    # -- locations and packages ----------------------------------------
    def _athera_bc_on_location(self, location, ctx):
        pickings = self._athera_bc_pickings()
        code = self._athera_bc_type().code
        is_source = any(self._athera_bc_inside(location, p.location_id) for p in pickings)
        is_dest = any(self._athera_bc_inside(location, p.location_dest_id) for p in pickings)
        pending = self.env["stock.move.line"].browse(ctx.get("pending_dest", [])).exists()
        if is_dest and code != "outgoing" and (pending or code == "incoming" or not is_source):
            if not pending:
                raise UserError(self.env._("Scan the products before their destination."))
            pending.write({"location_dest_id": location.id, "athera_dest_scanned": True})
            ctx["pending_dest"] = []
            return self.env._("%(count)s line(s) to %(location)s.", count=len(pending), location=location.display_name)
        if is_source and code != "incoming":
            ctx["location_id"] = location.id
            return self.env._("Source: %s", location.display_name)
        raise UserError(self.env._("%s is not a location of this operation.", location.display_name))

    def _athera_bc_on_package(self, package, ctx):
        code = self._athera_bc_type().code
        lines = self._athera_bc_lines().filtered(lambda ml: ml.package_id == package)
        if lines:
            for line in lines:
                line.write({"athera_qty_scanned": line.quantity, "result_package_id": package.id})
            ctx["pending_dest"] = [*ctx.get("pending_dest", []), *lines.ids]
            return self.env._("Package %s taken.", package.name)
        quants = package.quant_ids.filtered(lambda q: q.quantity > 0)
        if quants and code != "incoming":
            pickings = self._athera_bc_pickings()
            if not any(self._athera_bc_inside(quants[0].location_id, p.location_id) for p in pickings):
                raise UserError(self.env._("Package %s is not in a source location.", package.name))
            for quant in quants:
                if quant.product_id not in self._athera_bc_moves().product_id and (
                    self._athera_bc_type().athera_restrict_product or self._name == "stock.picking.batch"
                ):
                    raise UserError(self.env._("%s is not in this document.", quant.product_id.display_name))
                line = self._athera_bc_new_line(quant.product_id, {"location_id": quant.location_id.id})
                line.write(
                    {
                        "package_id": package.id,
                        "result_package_id": package.id,
                        "lot_id": quant.lot_id.id,
                        "athera_qty_scanned": quant.quantity,
                    }
                )
                ctx["pending_dest"] = [*ctx.get("pending_dest", []), line.id]
            return self.env._("Package %s taken.", package.name)
        if not quants:
            lines = self._athera_bc_lines().filtered(lambda ml: ml.athera_qty_scanned and not ml.result_package_id)
            if not lines:
                raise UserError(self.env._("Scan the products before their package."))
            lines.result_package_id = package
            return self.env._("%(count)s line(s) in package %(package)s.", count=len(lines), package=package.name)
        raise UserError(self.env._("Package %s cannot be used here.", package.name))

    def _athera_bc_put_in_pack(self):
        lines = self._athera_bc_lines().filtered(lambda ml: ml.athera_qty_scanned and not ml.result_package_id)
        if not lines:
            raise UserError(self.env._("Nothing scanned to put in a package."))
        package = self.env["stock.package"].create({"company_id": lines.company_id[:1].id})
        lines.result_package_id = package
        return self.env._("Package %s created.", package.name)

    # -- validation -----------------------------------------------------
    def _athera_bc_check(self):
        picking_type = self._athera_bc_type()
        lines = self._athera_bc_pickings().move_line_ids
        scanned = lines.filtered("athera_qty_scanned")
        if not scanned:
            raise UserError(self.env._("Nothing has been scanned yet."))
        if picking_type.athera_full_scan:
            open_lines = lines.filtered(lambda ml: ml.athera_qty_scanned < ml.quantity)
            if open_lines or self._athera_bc_moves().filtered(lambda m: not m.move_line_ids):
                raise UserError(self.env._("Every line must be scanned before validating."))
        if picking_type.athera_scan_dest == "mandatory" and scanned.filtered(lambda ml: not ml.athera_dest_scanned):
            raise UserError(self.env._("Scan the destination location of every line."))
        if (
            picking_type.athera_require_lot
            and self._athera_bc_uses_lots()
            and scanned.filtered(
                lambda ml: ml.product_id.tracking in ("lot", "serial") and not ml.lot_id and not ml.lot_name
            )
        ):
            raise UserError(self.env._("Scan the lot/serial number of every tracked product."))
        return lines, scanned

    def _athera_bc_validate(self):
        lines, scanned = self._athera_bc_check()
        (lines - scanned).unlink()
        for line in scanned:
            line.write({"quantity": line.athera_qty_scanned, "picked": True})
        res = self.with_context(athera_barcode_validate=True)._athera_bc_done()
        return res if isinstance(res, dict) else None
