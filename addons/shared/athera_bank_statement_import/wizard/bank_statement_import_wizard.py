from odoo import _, fields, models
from odoo.exceptions import UserError


class AtheraBankStatementImportWizard(models.TransientModel):
    _name = "athera.bank.statement.import.wizard"
    _description = "Athera import mutasi bank"

    def _default_journal(self):
        return self.env["account.journal"].search(
            [("type", "=", "bank"), *self.env["account.journal"]._check_company_domain(self.env.company)], limit=1
        )

    journal_id = fields.Many2one(
        "account.journal",
        string="Jurnal bank",
        required=True,
        domain=[("type", "=", "bank")],
        default=_default_journal,
    )
    data_file = fields.Binary(string="File mutasi", required=True, attachment=False)
    filename = fields.Char()

    def action_import(self):
        self.ensure_one()
        if not self.data_file:
            raise UserError(_("Pilih file mutasi."))
        lines = self.env["athera.bank.statement.import"]._import_file(
            self.journal_id, self.data_file.content, self.filename
        )
        return {
            "type": "ir.actions.act_window",
            "name": _("Mutasi diimpor"),
            "res_model": "account.bank.statement.line",
            "view_mode": "list,form",
            "domain": [("id", "in", lines.ids)],
            "context": {"create": False},
        }
