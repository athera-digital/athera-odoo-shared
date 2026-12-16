from odoo import fields, models


class AtheraPphFinalYear(models.Model):
    _name = "athera.pph.final.year"
    _description = "Omzet PPh Final di luar sistem"
    _order = "year desc"

    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(related="company_id.currency_id")
    year = fields.Integer(string="Tahun pajak", required=True)
    outside_turnover = fields.Monetary(
        string="Omzet di luar sistem",
        help="Omzet usaha dan pekerjaan bebas yang tidak dicatat di Odoo (pasangan, usaha lain). "
        "Hanya dihitung untuk batas Rp4,8 miliar.",
    )

    _company_year_unique = models.Constraint("unique (company_id, year)", "Satu baris per perusahaan dan tahun.")
