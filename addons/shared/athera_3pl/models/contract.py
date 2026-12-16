from datetime import date, datetime, time, timedelta

import pytz

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

STORAGE_BASES = [
    ("pallet_day", "Per palet per hari"),
    ("m3_day", "Per m³ per hari"),
    ("location_month", "Per lokasi per bulan"),
]
HANDLING_BASES = [
    ("order", "Per order"),
    ("line", "Per baris"),
    ("unit", "Per unit"),
    ("pallet", "Per palet"),
]


def local_tz(env):
    return pytz.timezone(env.user.tz or "Asia/Jakarta")


def day_bounds_utc(env, date_from, date_to):
    """Naive UTC datetimes [start of date_from, start of the day after date_to) in the user's time zone."""
    tz = local_tz(env)

    def to_utc(day):
        return tz.localize(datetime.combine(day, time.min)).astimezone(pytz.utc).replace(tzinfo=None)

    return to_utc(date_from), to_utc(date_to + timedelta(days=1))


def outermost(package):
    while package.parent_package_id:
        package = package.parent_package_id
    return package


class Athera3plContract(models.Model):
    _name = "athera.3pl.contract"
    _description = "3PL contract (storage and handling rates for one customer)"
    _order = "partner_id, date_start desc"
    _check_company_auto = True

    name = fields.Char(string="Nomor kontrak", required=True)
    partner_id = fields.Many2one("res.partner", string="Pelanggan (pemilik stok)", required=True, index=True)
    warehouse_id = fields.Many2one("stock.warehouse", string="Gudang", required=True, check_company=True)
    company_id = fields.Many2one(related="warehouse_id.company_id", store=True, index=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    date_start = fields.Date(string="Mulai", required=True)
    date_end = fields.Date(string="Berakhir")
    active = fields.Boolean(default=True)
    storage_basis = fields.Selection(STORAGE_BASES, string="Dasar biaya simpan", required=True, default="pallet_day")
    storage_rate = fields.Monetary(string="Tarif simpan", help="IDR, belum termasuk pajak.")
    storage_product_id = fields.Many2one(
        "product.product", string="Produk jasa simpan", domain="[('type', '=', 'service')]", check_company=True
    )
    min_monthly_charge = fields.Monetary(string="Biaya simpan minimum per bulan")
    handling_rate_ids = fields.One2many("athera.3pl.handling.rate", "contract_id", string="Tarif handling")
    snapshot_ids = fields.One2many("athera.3pl.snapshot", "contract_id", string="Snapshot")
    billing_ids = fields.One2many("athera.3pl.billing", "contract_id", string="Tagihan")

    _storage_rate_positive = models.Constraint("CHECK(storage_rate >= 0)", "Tarif simpan tidak boleh negatif.")
    _min_charge_positive = models.Constraint("CHECK(min_monthly_charge >= 0)", "Biaya minimum tidak boleh negatif.")
    _dates = models.Constraint(
        "CHECK(date_end IS NULL OR date_end >= date_start)", "Tanggal berakhir harus pada/sesudah tanggal mulai."
    )

    @api.constrains("partner_id", "warehouse_id", "date_start", "date_end", "active")
    def _check_overlap(self):
        for contract in self.filtered("active"):
            others = self.search(
                [
                    ("id", "!=", contract.id),
                    ("partner_id", "=", contract.partner_id.id),
                    ("warehouse_id", "=", contract.warehouse_id.id),
                    ("date_start", "<=", contract.date_end or date.max),
                    "|",
                    ("date_end", "=", False),
                    ("date_end", ">=", contract.date_start),
                ]
            )
            if others:
                raise ValidationError(
                    _(
                        "Kontrak %(new)s bertumpang tindih dengan %(old)s untuk pelanggan dan gudang yang sama. "
                        "Akhiri kontrak lama dulu, lalu mulai kontrak baru keesokan harinya.",
                        new=contract.name,
                        old=", ".join(others.mapped("name")),
                    )
                )

    @api.constrains("storage_rate", "storage_product_id", "min_monthly_charge")
    def _check_storage_product(self):
        for contract in self:
            if (contract.storage_rate or contract.min_monthly_charge) and not contract.storage_product_id:
                raise ValidationError(_("Isi produk jasa simpan untuk kontrak %s.", contract.name))

    def _period(self, date_from, date_to):
        """The part of [date_from, date_to] the contract runs, or None."""
        self.ensure_one()
        start = max(date_from, self.date_start)
        end = min(date_to, self.date_end or date_to)
        return (start, end) if start <= end else None

    def _internal_locations(self):
        self.ensure_one()
        return self.env["stock.location"].search(
            [("id", "child_of", self.warehouse_id.view_location_id.id), ("usage", "=", "internal")]
        )


class Athera3plHandlingRate(models.Model):
    _name = "athera.3pl.handling.rate"
    _description = "3PL handling rate"
    _order = "contract_id, direction, sequence, id"

    contract_id = fields.Many2one("athera.3pl.contract", required=True, ondelete="cascade", index=True)
    sequence = fields.Integer(default=10)
    direction = fields.Selection([("in", "Masuk (inbound)"), ("out", "Keluar (outbound)")], required=True)
    basis = fields.Selection(HANDLING_BASES, string="Dasar", required=True, default="order")
    rate = fields.Monetary(string="Tarif", required=True)
    currency_id = fields.Many2one(related="contract_id.currency_id")
    product_id = fields.Many2one(
        "product.product", string="Produk jasa", required=True, domain="[('type', '=', 'service')]"
    )

    _rate_positive = models.Constraint("CHECK(rate >= 0)", "Tarif tidak boleh negatif.")
