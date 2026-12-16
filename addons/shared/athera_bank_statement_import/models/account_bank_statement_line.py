from odoo import fields, models


class AccountBankStatementLine(models.Model):
    _inherit = "account.bank.statement.line"

    athera_import_key = fields.Char(string="Kunci impor", readonly=True, copy=False, index="btree_not_null")
