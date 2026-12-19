from odoo import fields, models


class AtheraApprovalCategory(models.Model):
    _inherit = "athera.approval.category"

    manager_approval = fields.Boolean(
        string="Employee's Manager",
        help="The manager of the requester's employee becomes a required level-1 approver.",
    )

    def _approver_vals(self, request):
        vals = super()._approver_vals(request)
        if not self.manager_approval:
            return vals
        employee = (
            self.env["hr.employee"]
            .sudo()
            .search(
                [("user_id", "=", request.request_owner_id.id), ("company_id", "=", request.company_id.id)], limit=1
            )
        )
        manager = employee.parent_id.user_id
        if manager and manager != request.request_owner_id:
            vals = [v for v in vals if v["user_id"] != manager.id]
            vals.insert(0, {"user_id": manager.id, "level": 1, "required": True, "from_category": True})
        return vals
