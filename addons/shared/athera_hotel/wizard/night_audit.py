from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import format_date


class AtheraHotelAuditWizard(models.TransientModel):
    _name = "athera.hotel.audit.wizard"
    _description = "Night Audit"

    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    date = fields.Date(string="Hotel Date", related="company_id.athera_hotel_date")
    in_house_count = fields.Integer(string="In-house Rooms", compute="_compute_preview")
    no_show_count = fields.Integer(string="Expected No-shows", compute="_compute_preview")
    warnings = fields.Text(compute="_compute_preview")
    charge_no_show_fee = fields.Boolean(
        string="Charge No-show Fee", default=lambda self: self.env.company.athera_hotel_no_show_fee
    )

    def _in_house(self):
        return self.env["athera.hotel.stay"].search(
            [
                ("company_id", "=", self.company_id.id),
                ("state", "=", "checked_in"),
                ("arrival", "<=", self.date),
                ("departure", ">", self.date),
            ]
        )

    def _no_shows(self):
        return self.env["athera.hotel.stay"].search(
            [("company_id", "=", self.company_id.id), ("state", "=", "confirmed"), ("arrival", "<=", self.date)]
        )

    def _overstays(self):
        return self.env["athera.hotel.stay"].search(
            [("company_id", "=", self.company_id.id), ("state", "=", "checked_in"), ("departure", "<=", self.date)]
        )

    @api.depends("company_id", "date")
    def _compute_preview(self):
        for wizard in self:
            wizard.in_house_count = len(wizard._in_house())
            wizard.no_show_count = len(wizard._no_shows())
            due = wizard._overstays()
            wizard.warnings = (
                self.env._(
                    "Departure due, not checked out: %s (no night is posted for them).",
                    ", ".join(stay.room_id.name or stay.name for stay in due),
                )
                if due
                else False
            )

    def action_run(self):
        self.ensure_one()
        company = self.company_id
        date = self.date
        if date > company._athera_today():
            raise UserError(self.env._("The night of %s has not come yet.", format_date(self.env, date)))
        if self.env["athera.hotel.audit"].search_count([("company_id", "=", company.id), ("date", "=", date)]):
            raise UserError(self.env._("The night of %s has already been audited.", format_date(self.env, date)))
        if not self.charge_no_show_fee and not self.env.user.has_group("athera_hotel.group_manager"):
            raise AccessError(self.env._("Only a hotel manager can waive the no-show fee."))
        in_house = self._in_house()
        revenue = 0.0
        for stay in in_house:
            line = stay.sale_line_id
            line.qty_delivered += 1
            stay.nights_posted += 1
            revenue += line.price_unit * (1 - (line.discount or 0.0) / 100)
        no_shows = self._no_shows()
        for stay in no_shows:
            line = stay.sale_line_id
            if self.charge_no_show_fee:
                line.write(
                    {
                        "product_uom_qty": 1,
                        "qty_delivered": 1,
                        "name": self.env._("%s — no-show fee", line.name),
                    }
                )
            else:
                line.write({"product_uom_qty": 0, "name": self.env._("%s — no-show, waived", line.name)})
        no_shows.sudo().write({"state": "no_show"})
        rooms = self.env["athera.hotel.room"].search([("company_id", "=", company.id)])
        available = len(rooms.filtered(lambda r: not r.block_ids.filtered(lambda b: b.date_from <= date < b.date_to)))
        audit = self.env["athera.hotel.audit"].create(
            {
                "date": date,
                "company_id": company.id,
                "posted_stay_ids": [(6, 0, in_house.ids)],
                "no_show_ids": [(6, 0, no_shows.ids)],
                "nights_posted": len(in_house),
                "room_revenue": revenue,
                "no_show_count": len(no_shows),
                "no_show_fee": self.charge_no_show_fee,
                "rooms_available": available,
                "occupancy": 100.0 * len(in_house) / available if available else 0.0,
                "warnings": self.warnings,
            }
        )
        company.sudo().athera_hotel_date = fields.Date.add(date, days=1)
        return {
            "type": "ir.actions.act_window",
            "res_model": "athera.hotel.audit",
            "res_id": audit.id,
            "view_mode": "form",
        }
