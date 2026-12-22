from odoo import api, models


class ResCompany(models.Model):
    _inherit = "res.company"

    @api.depends("country_id")
    def _compute_vat_disabled_available(self):
        """Offer CE *Not Subject to VAT* (``vat_disabled``) to Indonesian companies: a non-PKP company."""
        super()._compute_vat_disabled_available()
        for company in self:
            if company.country_code == "ID":
                company.vat_disabled_available = True
