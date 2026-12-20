from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    athera_payroll_journal_id = fields.Many2one("account.journal", string="Payroll Journal")
    athera_payroll_payable_account_id = fields.Many2one(
        "account.account", string="Salary Payable Account", help="Net pay per employee is credited here."
    )

    def _athera_payroll_journal(self):
        """The payroll journal of the company, created on first use."""
        self.ensure_one()
        if self.athera_payroll_journal_id:
            return self.athera_payroll_journal_id
        journal = self.env["account.journal"].search(
            [("company_id", "=", self.id), ("code", "=", "GAJI"), ("type", "=", "general")], limit=1
        ) or self.env["account.journal"].sudo().create(
            {"name": self.env._("Payroll"), "code": "GAJI", "type": "general", "company_id": self.id}
        )
        self.sudo().athera_payroll_journal_id = journal
        return journal
