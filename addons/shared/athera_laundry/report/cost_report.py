from datetime import datetime, time, timedelta

import pytz

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..models.service_level import shop_tz


class AtheraLaundryReport(models.AbstractModel):
    _name = "athera.laundry.report"
    _description = "Athera laundry reports"

    @api.model
    def consumable_cost(self, date_from, date_to, company_id=None):
        """Consumables moved to the usage location in the period (net of returns), ÷ kg received."""
        date_from, date_to = fields.Date.to_date(date_from), fields.Date.to_date(date_to)
        if date_from > date_to:
            raise UserError(_("Tanggal awal harus sebelum tanggal akhir."))
        company = self.env["res.company"].browse(company_id) if company_id else self.env.company
        company.check_access("read")
        usage = company.athera_laundry_usage_location_id
        if not usage:
            raise UserError(_("Isi 'Lokasi pemakaian bahan' di pengaturan perusahaan %s dulu.", company.name))
        tz = shop_tz(self.env)

        def to_utc(day):
            return tz.localize(datetime.combine(day, time.min)).astimezone(pytz.utc).replace(tzinfo=None)

        start, end = to_utc(date_from), to_utc(date_to + timedelta(days=1))
        moves = self.env["stock.move"].search(
            [
                ("company_id", "=", company.id),
                ("state", "=", "done"),
                ("date", ">=", start),
                ("date", "<", end),
                "|",
                ("location_dest_id", "child_of", usage.id),
                ("location_id", "child_of", usage.id),
            ]
        )
        rows = {}
        for move in moves:
            to_usage = move.location_dest_id._child_of(usage)
            if to_usage == move.location_id._child_of(usage):
                continue  # inside the usage location
            sign = 1 if to_usage else -1
            row = rows.setdefault(
                move.product_id.id,
                {"product": move.product_id.display_name, "uom": move.product_id.uom_id.name, "qty": 0.0, "cost": 0.0},
            )
            row["qty"] += sign * move.quantity_product_uom
            row["cost"] += sign * abs(move.value)
        orders = self.env["athera.laundry.order"].search(
            [
                ("company_id", "=", company.id),
                ("state", "!=", "cancel"),
                ("date_received", ">=", start),
                ("date_received", "<", end),
            ]
        )
        kg = round(sum(orders.mapped("weight_kg")), 2)
        currency = company.currency_id
        total = currency.round(sum(row["cost"] for row in rows.values()))
        for row in rows.values():
            row["qty"] = round(row["qty"], 3)
            row["cost"] = currency.round(row["cost"])
        return {
            "title": _("Biaya bahan per kg"),
            "company": company.name,
            "date_from": date_from.isoformat(),
            "date_to": date_to.isoformat(),
            "rows": sorted(rows.values(), key=lambda r: r["product"]),
            "total_cost": total,
            "kg": kg,
            "orders": len(orders),
            "cost_per_kg": currency.round(total / kg) if kg else None,
        }


class AtheraLaundryCostHtml(models.AbstractModel):
    _name = "report.athera_laundry.report_cost"
    _description = "Athera laundry cost per kg screen"

    @api.model
    def _get_report_values(self, docids, data=None):
        data = data or {}
        values = self.env["athera.laundry.report"].consumable_cost(
            data.get("date_from"), data.get("date_to"), data.get("company_id")
        )
        return {"doc_ids": docids, "values": values}
