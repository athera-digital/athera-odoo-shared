from odoo import Command, _, fields, models
from odoo.exceptions import UserError

# PMK 71/PMK.03/2022 Pasal 3 huruf c as amended by PMK 11/2025 Pasal 17:
# 10 % x 11/12 x 12 % (UU PPN Pasal 7 ayat (1) huruf b) of the amount billed = 1.1 %.
PPN_BT_RATE = 1.1


class ResCompany(models.Model):
    _inherit = "res.company"

    athera_ppn_bt_tax_id = fields.Many2one("account.tax", string="Pajak PPN Besaran Tertentu", readonly=True)

    def action_athera_create_ppn_bt_tax(self):
        """Create (once) the 1.1 % PPN besaran tertentu sale tax, posted to the PPN Keluaran account."""
        self.ensure_one()
        Tax = self.env["account.tax"].with_company(self)
        tax = Tax.search([("company_id", "=", self.id), ("athera_is_ppn_bt", "=", True)], limit=1)
        if not tax:
            ppn = self.env["account.chart.template"].with_company(self).ref("tax_ST4", raise_if_not_found=False)
            tax_lines = ppn.invoice_repartition_line_ids.filtered(lambda r: r.repartition_type == "tax") if ppn else []
            account = tax_lines and tax_lines.account_id
            if not account:
                raise UserError(_("Pajak PPN 12% (CoA Indonesia) tidak ditemukan; pasang CoA Indonesia dulu."))
            name = "PPN Besaran Tertentu"
            group = self.env["account.tax.group"].search([("name", "=", name), ("company_id", "=", self.id)], limit=1)
            group = group or self.env["account.tax.group"].create({"name": name, "company_id": self.id})
            tax = Tax.create(
                {
                    "name": f"{name} 1,1%",
                    "description": "1,1%",
                    "invoice_label": "PPN 1,1%",
                    "amount_type": "percent",
                    "amount": PPN_BT_RATE,
                    "type_tax_use": "sale",
                    "company_id": self.id,
                    "tax_group_id": group.id,
                    "athera_is_ppn_bt": True,
                    **{
                        f"{doc}_repartition_line_ids": [
                            Command.create({"document_type": doc, "repartition_type": "base"}),
                            Command.create(
                                {"document_type": doc, "repartition_type": "tax", "account_id": account[:1].id}
                            ),
                        ]
                        for doc in ("invoice", "refund")
                    },
                }
            )
        self.athera_ppn_bt_tax_id = tax
        return True
