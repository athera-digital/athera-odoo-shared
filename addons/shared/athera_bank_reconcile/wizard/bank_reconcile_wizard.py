from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError


class AtheraBankReconcileWizard(models.TransientModel):
    _name = "athera.bank.reconcile.wizard"
    _description = "Athera cocokkan mutasi bank"

    st_line_id = fields.Many2one("account.bank.statement.line", string="Mutasi", required=True, readonly=True)
    currency_id = fields.Many2one(related="st_line_id.company_id.currency_id")
    st_date = fields.Date(related="st_line_id.date", string="Tanggal")
    st_label = fields.Char(related="st_line_id.payment_ref", string="Keterangan")
    st_amount = fields.Monetary(related="st_line_id.amount", string="Jumlah mutasi")
    open_amount = fields.Monetary(string="Belum dicocokkan", readonly=True)
    candidate_ids = fields.One2many("athera.bank.reconcile.candidate", "wizard_id", string="Kandidat")
    writeoff_ids = fields.One2many("athera.bank.reconcile.writeoff", "wizard_id", string="Write-off")
    remaining = fields.Monetary(string="Sisa setelah dicocokkan", compute="_compute_remaining")

    @api.model
    def _create_for(self, st_line):
        candidates = st_line._athera_candidates()
        return self.create(
            {
                "st_line_id": st_line.id,
                "open_amount": st_line._athera_remaining(),
                "candidate_ids": [
                    Command.create({"move_line_id": aml.id, "score": score}) for aml, score in candidates
                ],
            }
        )

    @api.depends("open_amount", "candidate_ids.selected", "candidate_ids.residual", "writeoff_ids.amount")
    def _compute_remaining(self):
        for wizard in self:
            sign = 1 if wizard.open_amount >= 0 else -1
            used = sum(abs(c.residual) for c in wizard.candidate_ids if c.selected) + sum(
                wizard.writeoff_ids.mapped("amount")
            )
            wizard.remaining = sign * max(abs(wizard.open_amount) - used, 0.0)

    def action_match(self):
        self.ensure_one()
        amls = self.candidate_ids.filtered("selected").move_line_id
        writeoffs = [{"account_id": w.account_id.id, "name": w.name, "amount": w.amount} for w in self.writeoff_ids]
        if not amls and not writeoffs:
            raise UserError(_("Pilih kandidat atau tambahkan baris write-off."))
        self.st_line_id._athera_reconcile(amls, writeoffs)
        return {"type": "ir.actions.act_window_close"}


class AtheraBankReconcileCandidate(models.TransientModel):
    _name = "athera.bank.reconcile.candidate"
    _description = "Athera kandidat rekonsiliasi"
    _order = "score desc, id"

    wizard_id = fields.Many2one("athera.bank.reconcile.wizard", required=True, ondelete="cascade")
    move_line_id = fields.Many2one("account.move.line", required=True, readonly=True)
    selected = fields.Boolean(string="Pilih")
    score = fields.Integer(string="Skor", readonly=True)
    currency_id = fields.Many2one(related="move_line_id.company_currency_id")
    move_id = fields.Many2one(related="move_line_id.move_id", string="Dokumen")
    date = fields.Date(related="move_line_id.date", string="Tanggal")
    partner_id = fields.Many2one(related="move_line_id.partner_id", string="Partner")
    account_id = fields.Many2one(related="move_line_id.account_id", string="Akun")
    residual = fields.Monetary(related="move_line_id.amount_residual", string="Sisa")


class AtheraBankReconcileWriteoff(models.TransientModel):
    _name = "athera.bank.reconcile.writeoff"
    _description = "Athera write-off rekonsiliasi"

    wizard_id = fields.Many2one("athera.bank.reconcile.wizard", required=True, ondelete="cascade")
    account_id = fields.Many2one(
        "account.account",
        string="Akun",
        required=True,
        domain=[("account_type", "not in", ("asset_cash", "off_balance"))],
    )
    name = fields.Char(string="Keterangan", required=True)
    amount = fields.Float(string="Jumlah", required=True, digits="Account")
