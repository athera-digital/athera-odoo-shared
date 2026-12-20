from odoo import api, fields, models


class AtheraHotelAudit(models.Model):
    """One night audit per company and hotel date: a night is never posted twice."""

    _name = "athera.hotel.audit"
    _description = "Night Audit"
    _order = "date desc"
    _check_company_auto = True

    name = fields.Char(compute="_compute_name", store=True)
    date = fields.Date(string="Hotel Date", required=True, readonly=True)
    company_id = fields.Many2one("res.company", required=True, readonly=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(related="company_id.currency_id")
    user_id = fields.Many2one("res.users", string="Run By", readonly=True, default=lambda self: self.env.user)
    posted_stay_ids = fields.Many2many(
        "athera.hotel.stay", "athera_hotel_audit_posted_rel", string="Stays Posted", readonly=True
    )
    no_show_ids = fields.Many2many(
        "athera.hotel.stay", "athera_hotel_audit_no_show_rel", string="No-show Stays", readonly=True
    )
    nights_posted = fields.Integer(readonly=True)
    room_revenue = fields.Monetary(string="Room Revenue", readonly=True)
    no_show_count = fields.Integer(string="No-shows", readonly=True)
    no_show_fee = fields.Boolean(string="No-show Fee Charged", readonly=True)
    rooms_available = fields.Integer(readonly=True)
    occupancy = fields.Float(string="Occupancy (%)", readonly=True)
    warnings = fields.Text(readonly=True)

    _date_company_unique = models.Constraint("UNIQUE(company_id, date)", "This hotel date has already been audited.")

    @api.depends("date")
    def _compute_name(self):
        for audit in self:
            audit.name = self.env._("Night audit %s", audit.date) if audit.date else ""
