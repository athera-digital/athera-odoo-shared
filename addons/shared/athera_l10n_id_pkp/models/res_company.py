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

    def _inverse_vat_disabled(self):
        """Toggle only the chart's PPN sales taxes, not every sales tax of the company as CE does.

        A non-PKP business still collects regional taxes such as PBJT (``athera_fnb``), which are sales taxes too.
        """
        indonesian = self.filtered(
            lambda c: c.country_code == "ID" and not c.parent_id and c.vat_disabled_available and c.chart_template
        )
        super(ResCompany, self - indonesian)._inverse_vat_disabled()
        for company in indonesian:
            chart = self.env["account.chart.template"].with_company(company)
            data = chart._get_chart_template_data(company.chart_template)
            ppn = self.env["account.tax"]
            for key, values in data["account.tax"].items():
                if values.get("type_tax_use") == "sale" and values.get("active", True):
                    ppn |= chart.ref(key, raise_if_not_found=False) or self.env["account.tax"]
            ppn.with_context(active_test=False).write({"active": not company.vat_disabled})
            default = data["res.company"][company.id].get("account_sale_tax_id")
            if company.vat_disabled:
                company.account_sale_tax_id = False
            else:
                company.account_sale_tax_id = chart.ref(default, raise_if_not_found=False)
