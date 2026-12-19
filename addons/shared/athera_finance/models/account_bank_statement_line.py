from odoo import models


class AccountBankStatementLine(models.Model):
    _inherit = "account.bank.statement.line"

    def _athera_check_access(self):
        # Bank reconciliation is a Finance task: Finance users may match lines too.
        if self.env.user.has_group("athera_finance.group_user"):
            return
        return super()._athera_check_access()
