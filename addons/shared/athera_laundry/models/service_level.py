from datetime import datetime, time, timedelta

import pytz

from odoo import fields, models


def shop_tz(env):
    return pytz.timezone(env.user.tz or "Asia/Jakarta")


class AtheraLaundryServiceLevel(models.Model):
    _name = "athera.laundry.service.level"
    _description = "Laundry service level (reguler, express, kilat)"
    _order = "sequence, id"
    _check_company_auto = True

    name = fields.Char(string="Layanan", required=True)
    sequence = fields.Integer(default=10)
    duration = fields.Integer(string="Lama", required=True)
    unit = fields.Selection([("hour", "Jam kerja"), ("day", "Hari")], string="Satuan", required=True, default="day")
    company_id = fields.Many2one("res.company", string="Perusahaan", index=True)
    active = fields.Boolean(default=True)

    _duration_positive = models.Constraint("CHECK(duration > 0)", "Lama layanan harus lebih dari 0.")

    def promised_date(self, received, company):
        """Promised ready time (naive UTC) for a drop-off at `received` (naive UTC).

        Days: ready at closing time `duration` days after the drop-off day (a drop-off after closing counts
        from the next day). Hours: counted inside opening hours only, every day of the week.
        """
        self.ensure_one()
        tz = shop_tz(self.env)
        opening = timedelta(hours=company.athera_laundry_open_hour)
        closing = timedelta(hours=company.athera_laundry_close_hour)
        local = pytz.utc.localize(received).astimezone(tz).replace(tzinfo=None)
        day = datetime.combine(local.date(), time.min)
        if self.unit == "day":
            if local >= day + closing:
                day += timedelta(days=1)
            ready = day + timedelta(days=self.duration) + closing
        else:
            remaining = timedelta(hours=self.duration)
            cursor = local
            while True:
                start = max(cursor, day + opening)
                if start >= day + closing:
                    day += timedelta(days=1)
                    cursor = day
                    continue
                available = day + closing - start
                if remaining <= available:
                    ready = start + remaining
                    break
                remaining -= available
                day += timedelta(days=1)
                cursor = day
        return tz.localize(ready).astimezone(pytz.utc).replace(tzinfo=None)
