from odoo import fields, models


class AtheraApprovalRefuse(models.TransientModel):
    _name = "athera.approval.refuse"
    _description = "Refuse Approval Request"

    request_id = fields.Many2one("athera.approval.request", required=True, ondelete="cascade")
    reason = fields.Text(required=True)

    def action_refuse(self):
        self.ensure_one()
        self.request_id._refuse(self.reason)
        return {"type": "ir.actions.act_window_close"}
