from datetime import datetime, time

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

COMMANDS = ("VALIDATE", "CANCEL", "MAIN", "PACK", "SCRAP", "PRINT", "FILL")
COMMAND_PREFIX = "ATH."


class AtheraBarcode(models.AbstractModel):
    """Entry points of the Barcode app: parsing, main menu, document lookup, figures."""

    _name = "athera.barcode"
    _description = "Barcode App"

    # ------------------------------------------------------------------
    # Parsing
    # ------------------------------------------------------------------
    @api.model
    def _codes(self, code):
        codes = {code, code.lstrip("0")}
        if len(code) == 14 and code.startswith("0"):
            codes.add(code[1:])
        return [c for c in codes if c]

    @api.model
    def _find_product(self, code):
        """Product and packaging (``product.uom``) for a code; GTIN-14 padding ignored."""
        codes = self._codes(code)
        product = (
            self.env["product.product"]
            .with_context(skip_preprocess_gs1=True)
            .search([("barcode", "in", codes)], limit=1)
        )
        if product:
            return product, self.env["product.uom"]
        packaging = self.env["product.uom"].search([("barcode", "in", codes)], limit=1)
        return packaging.product_id, packaging

    @api.model
    def _parse(self, barcode, company=None):
        """Read a scan. Returns a dict with any of: command, product, packaging, qty, lot_name,
        expiry, location, package, lots (stock.lot records with that name)."""
        company = company or self.env.company
        if barcode.upper().startswith(COMMAND_PREFIX):
            return {"command": barcode.upper()[len(COMMAND_PREFIX) :]}
        res = {}
        nomenclature = company.nomenclature_id
        company_domain = [("company_id", "in", [False, company.id])]
        if nomenclature.is_gs1_nomenclature:
            try:
                parts = nomenclature.parse_barcode(barcode) or []
            except (UserError, ValidationError, ValueError):
                parts = []
            for part in parts if isinstance(parts, list) else []:
                kind, value = part["type"], part.get("value")
                if kind == "product":
                    res["product"], res["packaging"] = self._find_product(str(value))
                elif kind == "lot":
                    res["lot_name"] = value
                elif kind == "quantity":
                    res["qty"] = value
                elif kind in ("expiration_date", "use_date"):
                    res["expiry"] = value
                elif kind in ("location", "location_dest"):
                    res["location"] = self.env["stock.location"].search(
                        [("barcode", "=", value), *company_domain], limit=1
                    )
                elif kind == "package":
                    res["package"] = self.env["stock.package"].search([("name", "=", value)], limit=1)
            if res.get("product") or res.get("location") or res.get("package"):
                return res
            res = {}
        product, packaging = self._find_product(barcode)
        if product:
            return {"product": product, "packaging": packaging}
        location = self.env["stock.location"].search([("barcode", "=", barcode), *company_domain], limit=1)
        if location:
            return {"location": location}
        package = self.env["stock.package"].search([("name", "=", barcode), *company_domain], limit=1)
        if package:
            return {"package": package}
        lots = self.env["stock.lot"].search([("name", "=", barcode), *company_domain])
        if lots:
            return {"lots": lots, "lot_name": barcode}
        if not nomenclature.is_gs1_nomenclature:
            parsed = nomenclature.parse_barcode(barcode)
            if isinstance(parsed, dict) and parsed.get("type") == "weight":
                product, packaging = self._find_product(parsed["base_code"])
                if product:
                    return {"product": product, "qty": parsed["value"]}
        return {"unknown": barcode}

    # ------------------------------------------------------------------
    # Screens
    # ------------------------------------------------------------------
    @api.model
    def _client_action(self, params):
        return {
            "type": "ir.actions.client",
            "tag": "athera_stock_barcode.main",
            "name": self.env._("Barcode"),
            "params": params,
            "target": "fullscreen",
        }

    @api.model
    def get_main_data(self):
        types = self.env["stock.picking.type"].search(
            [("company_id", "in", self.env.companies.ids), ("active", "=", True)], order="sequence, id"
        )
        Quant = self.env["stock.quant"]
        is_manager = self.env.user.has_group("stock.group_stock_manager")
        return {
            "company": self.env.company.name,
            "user": self.env.user.name,
            "is_manager": is_manager,
            "types": [
                {
                    "id": t.id,
                    "name": t.name,
                    "warehouse": t.warehouse_id.name or "",
                    "code": t.code,
                    "ready": t.count_picking_ready,
                    "waiting": t.count_picking_waiting,
                    "late": t.count_picking_late,
                }
                for t in types
                if t.count_picking_ready or t.count_picking_waiting or t.count_picking_late
            ],
            "batches": self.env["stock.picking.batch"].search_count([("state", "=", "in_progress")]),
            "counts": Quant.search_count(Quant._athera_count_domain()),
        }

    @api.model
    def get_type_pickings(self, type_id):
        picking_type = self.env["stock.picking.type"].browse(type_id)
        pickings = self.env["stock.picking"].search(
            [("picking_type_id", "=", picking_type.id), ("state", "in", ("assigned", "confirmed", "waiting"))],
            order="scheduled_date, id",
        )
        return {
            "name": picking_type.display_name,
            "pickings": [
                {
                    "id": p.id,
                    "name": p.name,
                    "partner": p.partner_id.display_name or "",
                    "origin": p.origin or "",
                    "scheduled": fields.Datetime.to_string(p.scheduled_date),
                    "state": p.state,
                    "late": bool(p.scheduled_date and p.scheduled_date < fields.Datetime.now()),
                }
                for p in pickings
            ],
        }

    @api.model
    def get_batches(self):
        batches = self.env["stock.picking.batch"].search([("state", "=", "in_progress")], order="scheduled_date, id")
        return [
            {
                "id": b.id,
                "name": b.name,
                "user": b.user_id.name or "",
                "type": b.picking_type_id.display_name or "",
                "pickings": len(b.picking_ids),
            }
            for b in batches
        ]

    @api.model
    def open_document(self, barcode):
        """Main menu scan: a transfer reference, a batch name or an operation-type barcode."""
        barcode = (barcode or "").strip()
        picking = self.env["stock.picking"].search([("name", "=", barcode)], limit=1)
        if picking:
            return {"ok": True, "screen": "picking", "id": picking.id}
        batch = self.env["stock.picking.batch"].search([("name", "=", barcode)], limit=1)
        if batch:
            return {"ok": True, "screen": "batch", "id": batch.id}
        picking_type = self.env["stock.picking.type"].search(
            [("barcode", "=", barcode), ("company_id", "in", self.env.companies.ids)], limit=1
        )
        if picking_type:
            return {"ok": True, "screen": "type", "type_id": picking_type.id}
        location = self.env["stock.location"].search(
            [("barcode", "=", barcode), ("usage", "in", ("internal", "transit"))], limit=1
        )
        if location:
            return {"ok": True, "screen": "count", "location_id": location.id}
        return {"ok": False, "message": self.env._("No transfer, batch or operation type for %s.", barcode)}

    # ------------------------------------------------------------------
    # Figures (overview / Insight)
    # ------------------------------------------------------------------
    @api.model
    def overview_figures(self, company_id=None):
        company = self.env["res.company"].browse(company_id) if company_id else self.env.company
        today = fields.Date.context_today(self)
        day_start = datetime.combine(today, time.min)
        month_start = datetime.combine(today.replace(day=1), time.min)
        Picking = self.env["stock.picking"]
        done = [("company_id", "=", company.id), ("state", "=", "done")]
        scanned = [*done, ("athera_scan_validated", "=", True)]
        month_done = Picking.search_count([*done, ("date_done", ">=", month_start)])
        month_scanned = Picking.search_count([*scanned, ("athera_scan_date", ">=", month_start)])
        Quant = self.env["stock.quant"]
        count_domain = [("company_id", "=", company.id), ("location_id.usage", "in", ("internal", "transit"))]
        return {
            "scanned_today": Picking.search_count([*scanned, ("athera_scan_date", ">=", day_start)]),
            "scanned_month": month_scanned,
            "scanned_share_month": round(100.0 * month_scanned / month_done, 1) if month_done else 0.0,
            "counts_open": Quant.search_count([*count_domain, ("user_id", "!=", False)]),
            "count_differences": Quant.search_count(
                [*count_domain, ("inventory_quantity_set", "=", True), ("inventory_diff_quantity", "!=", 0)]
            ),
        }
