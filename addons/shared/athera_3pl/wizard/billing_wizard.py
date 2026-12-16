from odoo import _, fields, models

MONTHS = [
    "Januari", "Februari", "Maret", "April", "Mei", "Juni",
    "Juli", "Agustus", "September", "Oktober", "November", "Desember",
]  # fmt: skip


class Athera3plBillingWizard(models.TransientModel):
    _name = "athera.3pl.billing.wizard"
    _description = "Run the 3PL monthly billing"

    year = fields.Integer(string="Tahun", required=True, default=lambda self: fields.Date.context_today(self).year)
    month = fields.Selection(
        [(str(i), name) for i, name in enumerate(MONTHS, start=1)],
        string="Bulan",
        required=True,
        default=lambda self: str(fields.Date.context_today(self).month),
    )
    company_id = fields.Many2one(
        "res.company", string="Perusahaan", required=True, default=lambda self: self.env.company
    )
    contract_ids = fields.Many2many(
        "athera.3pl.contract",
        string="Kontrak",
        domain="[('company_id', '=', company_id)]",
        help="Kosongkan untuk semua kontrak.",
    )

    def action_run(self):
        self.ensure_one()
        result = self.env["athera.3pl.billing"].run(
            self.year, int(self.month), self.contract_ids.ids, self.company_id.id
        )
        moves = self.env["account.move"].browse([item["invoice_id"] for item in result["created"]])
        message = _(
            "%(created)s invoice draft dibuat, %(skipped)s dilewati (sudah ditagih), %(nothing)s tanpa tagihan.",
            created=len(result["created"]),
            skipped=len(result["skipped"]),
            nothing=len(result["nothing"]),
        )
        return {
            "type": "ir.actions.act_window",
            "name": message,
            "res_model": "account.move",
            "view_mode": "list,form",
            "domain": [("id", "in", moves.ids)],
            "target": "current",
        }
