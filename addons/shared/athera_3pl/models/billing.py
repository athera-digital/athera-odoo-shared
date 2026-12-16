import calendar
import io
from collections import defaultdict
from datetime import date, timedelta

import xlsxwriter

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import float_round
from odoo.tools.binary import BinaryBytes

from .contract import HANDLING_BASES, STORAGE_BASES, day_bounds_utc, outermost

STORAGE_UNITS = {"pallet_day": "palet-hari", "m3_day": "m³-hari", "location_month": "lokasi-bulan"}


class Athera3plBilling(models.Model):
    """One monthly billing of one contract. Also the API: ``POST /json/2/athera.3pl.billing/run``."""

    _name = "athera.3pl.billing"
    _description = "3PL monthly billing"
    _order = "date_from desc, contract_id"

    contract_id = fields.Many2one("athera.3pl.contract", string="Kontrak", required=True, ondelete="restrict")
    partner_id = fields.Many2one(related="contract_id.partner_id", store=True)
    company_id = fields.Many2one(related="contract_id.company_id", store=True)
    date_from = fields.Date(string="Dari", required=True)
    date_to = fields.Date(string="Sampai", required=True)
    move_id = fields.Many2one("account.move", string="Invoice", ondelete="set null", readonly=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    amount_untaxed = fields.Monetary(related="move_id.amount_untaxed", string="Jumlah (excl. pajak)")
    state = fields.Selection(related="move_id.state", string="Status invoice")

    _contract_month_uniq = models.Constraint("UNIQUE(contract_id, date_from)", "Satu tagihan per kontrak per bulan.")

    # ------------------------------------------------------------------ access / input
    def _check_biller(self, company_id):
        user = self.env.user
        if not (user.has_group("account.group_account_invoice") and user.has_group("stock.group_stock_user")):
            raise AccessError(_("Anda perlu hak Invoicing dan Inventory untuk menjalankan tagihan 3PL."))
        company = self.env["res.company"].browse(company_id) if company_id else self.env.company
        if company not in user.company_ids:
            raise AccessError(_("Anda tidak punya akses ke perusahaan ini."))
        if company.currency_id.name != "IDR":
            raise UserError(_("Tagihan 3PL hanya untuk perusahaan dengan mata uang IDR."))
        return company

    # ------------------------------------------------------------------ amounts
    def _storage(self, contract, start, end, month_days):
        """(quantity, snapshots) for the storage line of ``contract`` over [start, end]."""
        snapshots = self.env["athera.3pl.snapshot"].search(
            [("contract_id", "=", contract.id), ("date", ">=", start), ("date", "<=", end)], order="date"
        )
        days = (end - start).days + 1
        if contract.storage_basis == "pallet_day":
            quantity = sum(snapshots.mapped("pallets"))
        elif contract.storage_basis == "m3_day":
            quantity = float_round(sum(snapshots.mapped("volume")), precision_digits=2)
        else:
            quantity = float_round(max(snapshots.mapped("locations") or [0]) * days / month_days, precision_digits=2)
        return quantity, snapshots

    def _handling(self, contract, start, end):
        """{direction: {basis: quantity}} and the move lines counted."""
        utc_from, utc_to = day_bounds_utc(self.env, start, end)
        lines = self.env["stock.move.line"].search(
            [
                ("state", "=", "done"),
                ("owner_id", "=", contract.partner_id.id),
                ("move_id.picking_type_id.warehouse_id", "=", contract.warehouse_id.id),
                ("move_id.picking_type_id.code", "in", ("incoming", "outgoing")),
                ("date", ">=", utc_from),
                ("date", "<", utc_to),
            ],
            order="date, id",
        )
        result = {}
        for direction, code in (("in", "incoming"), ("out", "outgoing")):
            group = lines.filtered(lambda line, c=code: line.move_id.picking_type_id.code == c)
            packages = group.result_package_id if direction == "in" else group.package_id | group.result_package_id
            result[direction] = {
                "order": len(group.picking_id),
                "line": len(group.move_id),
                "unit": float_round(sum(group.mapped("quantity_product_uom")), precision_digits=2),
                "pallet": len({outermost(package).id for package in packages}),
            }
        return result, lines

    def _invoice_lines(self, contract, start, end):
        month_days = calendar.monthrange(start.year, start.month)[1]
        days = (end - start).days + 1
        storage_qty, snapshots = self._storage(contract, start, end, month_days)
        handling, move_lines = self._handling(contract, start, end)
        period = f"{start.strftime('%d/%m/%Y')}–{end.strftime('%d/%m/%Y')}"
        storage_label = dict(STORAGE_BASES)[contract.storage_basis]
        lines = []
        if storage_qty and contract.storage_rate:
            lines.append(
                {
                    "product_id": contract.storage_product_id.id,
                    "name": _("Penyimpanan %(basis)s, %(period)s", basis=storage_label.lower(), period=period),
                    "quantity": storage_qty,
                    "price_unit": contract.storage_rate,
                }
            )
        storage_amount = storage_qty * contract.storage_rate
        minimum = float_round(contract.min_monthly_charge * days / month_days, precision_digits=0)
        if minimum > storage_amount:
            lines.append(
                {
                    "product_id": contract.storage_product_id.id,
                    "name": _("Kekurangan biaya minimum penyimpanan, %s", period),
                    "quantity": 1,
                    "price_unit": float_round(minimum - storage_amount, precision_digits=0),
                }
            )
        basis_labels = dict(HANDLING_BASES)
        for rate in contract.handling_rate_ids:
            quantity = handling[rate.direction][rate.basis]
            if quantity and rate.rate:
                lines.append(
                    {
                        "product_id": rate.product_id.id,
                        "name": _(
                            "Handling %(direction)s %(basis)s, %(period)s",
                            direction=_("masuk") if rate.direction == "in" else _("keluar"),
                            basis=basis_labels[rate.basis].lower(),
                            period=period,
                        ),
                        "quantity": quantity,
                        "price_unit": rate.rate,
                    }
                )
        detail = {
            "contract": contract,
            "start": start,
            "end": end,
            "storage_qty": storage_qty,
            "snapshots": snapshots,
            "handling": handling,
            "move_lines": move_lines,
            "lines": lines,
        }
        return lines, detail

    # ------------------------------------------------------------------ XLSX detail
    def _detail_xlsx(self, detail):
        contract = detail["contract"]
        buffer = io.BytesIO()
        book = xlsxwriter.Workbook(buffer, {"in_memory": True})
        head = book.add_format({"bold": True, "bottom": 1})
        title = book.add_format({"bold": True, "font_size": 13})
        money = book.add_format({"num_format": "#,##0"})
        number = book.add_format({"num_format": "#,##0.00"})
        sheet = book.add_worksheet("Ringkasan")
        sheet.write(0, 0, _("Rincian tagihan 3PL %s", contract.name), title)
        sheet.write(
            1,
            0,
            f"{contract.partner_id.display_name} · {contract.warehouse_id.name} · "
            f"{detail['start'].isoformat()} s/d {detail['end'].isoformat()}",
        )
        sheet.write_row(3, 0, [_("Uraian"), _("Kuantitas"), _("Tarif"), _("Jumlah")], head)
        for row, line in enumerate(detail["lines"], start=4):
            sheet.write(row, 0, line["name"])
            sheet.write_number(row, 1, line["quantity"], number)
            sheet.write_number(row, 2, line["price_unit"], money)
            sheet.write_number(row, 3, line["quantity"] * line["price_unit"], money)
        sheet.set_column(0, 0, 60)
        sheet.set_column(1, 3, 16)

        sheet = book.add_worksheet("Snapshot harian")
        sheet.write_row(0, 0, [_("Tanggal"), _("Palet"), _("Volume (m³)"), _("Lokasi")], head)
        for row, snap in enumerate(detail["snapshots"], start=1):
            sheet.write_row(row, 0, [snap.date.isoformat(), snap.pallets, snap.volume, snap.locations])
        sheet.write(len(detail["snapshots"]) + 2, 0, _("Dasar tagih: %s", STORAGE_UNITS[contract.storage_basis]))
        sheet.write_number(len(detail["snapshots"]) + 2, 1, detail["storage_qty"], number)
        sheet.set_column(0, 3, 14)

        sheet = book.add_worksheet("Handling")
        sheet.write_row(
            0, 0, [_("Tanggal"), _("Transfer"), _("Arah"), _("Produk"), _("Lot"), _("Kuantitas"), _("Palet")], head
        )
        for row, line in enumerate(detail["move_lines"], start=1):
            package = line.result_package_id or line.package_id
            sheet.write_row(
                row,
                0,
                [
                    fields.Datetime.context_timestamp(self, line.date).strftime("%Y-%m-%d %H:%M"),
                    line.picking_id.name or "",
                    _("Masuk") if line.move_id.picking_type_id.code == "incoming" else _("Keluar"),
                    line.product_id.display_name,
                    line.lot_id.name or "",
                    line.quantity_product_uom,
                    outermost(package).name if package else "",
                ],
            )
        sheet.set_column(0, 6, 18)
        book.close()
        return buffer.getvalue()

    # ------------------------------------------------------------------ run
    @api.model
    def run(self, year, month, contract_ids=None, company_id=None):
        """Draft invoices for every contract running in the month; returns created / skipped / nothing."""
        company = self._check_biller(company_id)
        year, month = int(year), int(month)
        if not 1 <= month <= 12:
            raise UserError(_("Bulan harus 1–12."))
        month_start = date(year, month, 1)
        month_end = date(year, month, calendar.monthrange(year, month)[1])
        domain = [("company_id", "=", company.id)]
        if contract_ids:
            domain.append(("id", "in", contract_ids))
        contracts = self.env["athera.3pl.contract"].search(domain).filtered(lambda c: c._period(month_start, month_end))

        missing = defaultdict(list)
        for contract in contracts:
            start, end = contract._period(month_start, month_end)
            have = set(
                self.env["athera.3pl.snapshot"]
                .search([("contract_id", "=", contract.id), ("date", ">=", start), ("date", "<=", end)])
                .mapped("date")
            )
            day = start
            while day <= end:
                if day not in have:
                    missing[contract.name].append(day.strftime("%d/%m"))
                day += timedelta(days=1)
        if missing:
            raise UserError(
                _(
                    "Snapshot harian belum lengkap, tagihan tidak dibuat: %s. "
                    "Isi snapshot yang hilang di Inventory → 3PL → Snapshot Harian.",
                    "; ".join(f"{name}: {', '.join(days)}" for name, days in missing.items()),
                )
            )

        result = {"created": [], "skipped": [], "nothing": []}
        for contract in contracts:
            start, end = contract._period(month_start, month_end)
            existing = self.search([("contract_id", "=", contract.id), ("date_from", "=", start)])
            if existing.move_id and existing.move_id.state != "cancel":
                result["skipped"].append({"contract": contract.name, "invoice": existing.move_id.name})
                continue
            existing.unlink()
            lines, detail = self._invoice_lines(contract, start, end)
            if not lines:
                result["nothing"].append({"contract": contract.name})
                continue
            move = (
                self.env["account.move"]
                .with_company(company)
                .create(
                    {
                        "move_type": "out_invoice",
                        "partner_id": contract.partner_id.id,
                        "invoice_origin": f"3PL {contract.name} {year}-{month:02d}",
                        "invoice_line_ids": [fields.Command.create(line) for line in lines],
                    }
                )
            )
            self.env["ir.attachment"].create(
                {
                    "name": f"rincian_3pl_{contract.name}_{year}_{month:02d}.xlsx".replace("/", "-"),
                    "res_model": "account.move",
                    "res_id": move.id,
                    "raw": BinaryBytes(self._detail_xlsx(detail)),
                }
            )
            self.create({"contract_id": contract.id, "date_from": start, "date_to": end, "move_id": move.id})
            result["created"].append(
                {"contract": contract.name, "invoice_id": move.id, "amount_untaxed": move.amount_untaxed}
            )
        return result
