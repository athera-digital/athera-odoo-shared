from collections import defaultdict

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

from .contract import day_bounds_utc

COLUMNS = ("opening", "qty_in", "qty_out", "closing")


class Athera3plReport(models.AbstractModel):
    """Stock statement per owner. API: ``POST /json/2/athera.3pl.report/stock_statement``."""

    _name = "athera.3pl.report"
    _description = "Athera 3PL reports"

    def _check_reader(self, company_id):
        user = self.env.user
        if not user.has_group("stock.group_stock_user"):
            raise AccessError(_("Anda perlu hak Inventory untuk membaca laporan stok pemilik."))
        company = self.env["res.company"].browse(company_id) if company_id else self.env.company
        if company not in user.company_ids:
            raise AccessError(_("Anda tidak punya akses ke perusahaan ini."))
        return company

    @api.model
    def stock_statement(self, partner_id, date_from, date_to, warehouse_id=None, company_id=None):
        company = self._check_reader(company_id)
        date_from, date_to = fields.Date.to_date(date_from), fields.Date.to_date(date_to)
        if not date_from or not date_to or date_from > date_to:
            raise UserError(_("Isi tanggal mulai pada/sebelum tanggal akhir."))
        partner = self.env["res.partner"].browse(int(partner_id)).exists()
        if not partner:
            raise UserError(_("Pelanggan tidak ditemukan."))
        warehouses = (
            self.env["stock.warehouse"].browse(int(warehouse_id))
            if warehouse_id
            else self.env["stock.warehouse"].search([("company_id", "=", company.id)])
        )
        if warehouses.company_id - company:
            raise UserError(_("Gudang bukan milik perusahaan ini."))
        inside = self.env["stock.location"].search(
            [("id", "child_of", warehouses.view_location_id.ids), ("usage", "=", "internal")]
        )
        utc_from, utc_to = day_bounds_utc(self.env, date_from, date_to)
        lines = self.env["stock.move.line"].search(
            [
                ("state", "=", "done"),
                ("owner_id", "=", partner.id),
                ("company_id", "=", company.id),
                ("date", "<", utc_to),
                "|",
                ("location_id", "in", inside.ids),
                ("location_dest_id", "in", inside.ids),
            ]
        )
        data = defaultdict(lambda: dict.fromkeys(COLUMNS, 0.0))
        for line in lines:
            src_in, dest_in = line.location_id in inside, line.location_dest_id in inside
            if src_in == dest_in:
                continue
            row = data[(line.product_id, line.lot_id)]
            qty = line.quantity_product_uom if dest_in else -line.quantity_product_uom
            if line.date < utc_from:
                row["opening"] += qty
            elif qty > 0:
                row["qty_in"] += qty
            else:
                row["qty_out"] -= qty
        rows = []
        totals = dict.fromkeys(COLUMNS, 0.0)
        for (product, lot), row in sorted(
            data.items(), key=lambda item: (item[0][0].display_name, item[0][1].name or "")
        ):
            row["closing"] = row["opening"] + row["qty_in"] - row["qty_out"]
            row = {key: product.uom_id.round(value) for key, value in row.items()}
            if not any(row.values()):
                continue
            rows.append(
                {
                    "product_id": product.id,
                    "product": product.display_name,
                    "default_code": product.default_code or "",
                    "lot": lot.name or "",
                    "uom": product.uom_id.name,
                    **row,
                }
            )
            for key in COLUMNS:
                totals[key] += row[key]
        return {
            "title": _("Laporan Stok Pemilik"),
            "company": company.name,
            "partner": partner.display_name,
            "warehouses": warehouses.mapped("name"),
            "date_from": date_from.isoformat(),
            "date_to": date_to.isoformat(),
            "rows": rows,
            "totals": totals,
        }
