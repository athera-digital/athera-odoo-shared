from odoo import Command, _, fields, models
from odoo.exceptions import UserError


class ResCompany(models.Model):
    _inherit = "res.company"

    athera_pbjt_rate = fields.Float(string="Tarif PBJT (%)", default=10.0)
    athera_pbjt_tax_id = fields.Many2one("account.tax", string="Pajak PBJT", readonly=True)

    def _athera_pbjt_account(self):
        Account = self.env["account.account"].with_company(self)
        account = Account.search(
            [("name", "=", "Utang PBJT"), ("account_type", "=", "liability_current"), ("company_ids", "in", self.id)],
            limit=1,
        )
        if account:
            return account
        code = 21990100
        while Account.search_count([("code", "=", str(code)), ("company_ids", "in", self.id)]):
            code += 1
        return Account.create({"code": str(code), "name": "Utang PBJT", "account_type": "liability_current"})

    def action_athera_create_pbjt_tax(self):
        """Create (once per rate) the PBJT sale tax, its group and the payable account."""
        self.ensure_one()
        rate = self.athera_pbjt_rate
        if not 0 < rate <= 10:
            raise UserError(_("Tarif PBJT harus di atas 0 dan paling tinggi 10% (UU 1/2022 HKPD)."))
        Tax = self.env["account.tax"].with_company(self)
        tax = Tax.search([("company_id", "=", self.id), ("athera_is_pbjt", "=", True), ("amount", "=", rate)], limit=1)
        if not tax:
            group = self.env["account.tax.group"].search([("name", "=", "PBJT"), ("company_id", "=", self.id)], limit=1)
            group = group or self.env["account.tax.group"].create({"name": "PBJT", "company_id": self.id})
            account = self._athera_pbjt_account()
            tax = Tax.create(
                {
                    "name": f"PBJT {rate:g}%",
                    "description": f"PBJT {rate:g}%",
                    "amount_type": "percent",
                    "amount": rate,
                    "type_tax_use": "sale",
                    "company_id": self.id,
                    "tax_group_id": group.id,
                    "athera_is_pbjt": True,
                    **{
                        f"{doc}_repartition_line_ids": [
                            Command.create({"document_type": doc, "repartition_type": "base"}),
                            Command.create({"document_type": doc, "repartition_type": "tax", "account_id": account.id}),
                        ]
                        for doc in ("invoice", "refund")
                    },
                }
            )
        self.athera_pbjt_tax_id = tax
        return True
