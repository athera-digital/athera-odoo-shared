from odoo import models
from odoo.tools.float_utils import float_repr


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    def _l10n_id_coretax_build_invoice_line_vals(self, vals, base_line):
        """Code-05 line: DPP nilai lain 11/12 of the amount billed, PPN 10 % of 12 % of it (1.1 % of the bill).

        PMK 71/PMK.03/2022 Pasal 3 huruf c jo. PMK 11/2025 Pasal 17: 10 % x 11/12 x 12 % x jumlah yang ditagih.
        """
        super()._l10n_id_coretax_build_invoice_line_vals(vals, base_line)
        if not self.tax_ids.filtered("athera_is_ppn_bt"):
            return
        idr = self.env.ref("base.IDR")
        tax_base = base_line["tax_details"]["total_excluded"]
        other_tax_base = idr.round(tax_base * 11 / 12)
        digits = self.currency_id.decimal_places
        vals["lines"][-1].update(
            {
                "OtherTaxBase": float_repr(other_tax_base, precision_digits=digits),
                "VATRate": 12,
                "VAT": float_repr(idr.round(other_tax_base * 12 / 100 * 10 / 100), precision_digits=digits),
            }
        )
