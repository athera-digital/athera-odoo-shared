from datetime import datetime

import pytz

from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    athera_hotel_date = fields.Date(
        string="Hotel Date",
        default=lambda self: fields.Date.context_today(self),
        help="The business date of the front office: the next night audit runs for this date and moves it one day.",
    )
    athera_hotel_checkin_hour = fields.Float(string="Check-in Time", default=14.0)
    athera_hotel_checkout_hour = fields.Float(string="Check-out Time", default=12.0)
    athera_hotel_no_show_fee = fields.Boolean(
        string="Charge No-show Fee", default=True, help="The night audit charges the first night to no-show guests."
    )

    def _athera_today(self):
        """Today in the company's time zone (Asia/Jakarta by default)."""
        self.ensure_one()
        zone = pytz.timezone(self.partner_id.tz or self.env.user.tz or "Asia/Jakarta")
        return datetime.now(zone).date()
