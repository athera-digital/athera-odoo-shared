from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class ResCompany(models.Model):
    _inherit = "res.company"

    athera_laundry_open_hour = fields.Float(string="Jam buka laundry", default=7.0)
    athera_laundry_close_hour = fields.Float(string="Jam tutup laundry", default=21.0)
    athera_laundry_unclaimed_days = fields.Integer(
        string="Belum diambil setelah (hari)", default=14, help="Cucian siap yang belum diambil lebih lama dari ini."
    )
    athera_laundry_usage_location_id = fields.Many2one(
        "stock.location",
        string="Lokasi pemakaian bahan",
        domain="[('usage', '=', 'inventory'), ('company_id', 'in', [id, False])]",
        help="Bahan (deterjen, pewangi, plastik) dipindah dari stok ke lokasi ini saat dipakai.",
    )

    @api.constrains("athera_laundry_open_hour", "athera_laundry_close_hour", "athera_laundry_unclaimed_days")
    def _check_athera_laundry_hours(self):
        for company in self:
            if not 0 <= company.athera_laundry_open_hour < company.athera_laundry_close_hour <= 24:
                raise ValidationError(_("Jam buka harus sebelum jam tutup, keduanya antara 00:00 dan 24:00."))
            if company.athera_laundry_unclaimed_days < 1:
                raise ValidationError(_("Batas hari belum diambil minimal 1."))
