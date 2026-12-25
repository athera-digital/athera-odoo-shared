from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

APPROVER_STATUS = [
    ("new", "Waiting for turn"),
    ("pending", "To approve"),
    ("approved", "Approved"),
    ("refused", "Refused"),
    ("cancel", "Not needed"),
]

# Set only by the request's actions (with sudo): approve, refuse, withdraw and the level/turn logic.
DECISION_FIELDS = {"status", "date_decided"}


class AtheraApprovalApprover(models.Model):
    """One approver's decision on one request."""

    _name = "athera.approval.approver"
    _description = "Approver"
    _order = "level, id"

    request_id = fields.Many2one("athera.approval.request", required=True, ondelete="cascade", index=True)
    company_id = fields.Many2one(related="request_id.company_id", store=True)
    user_id = fields.Many2one(
        "res.users", string="Approver", required=True, domain="[('share', '=', False)]", index=True
    )
    level = fields.Integer(default=1, required=True)
    required = fields.Boolean()
    from_category = fields.Boolean(string="From Type", readonly=True)
    status = fields.Selection(APPROVER_STATUS, default="new", required=True, readonly=True)
    date_decided = fields.Datetime(string="Decided On", readonly=True)

    _user_unique = models.Constraint("UNIQUE(request_id, user_id)", "An approver can be listed once per request.")
    _level_positive = models.Constraint("CHECK(level >= 1)", "Level starts at 1.")

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and any(DECISION_FIELDS & set(vals) for vals in vals_list):
            raise AccessError(self.env._("An approver's decision is set by the approve and refuse actions only."))
        lines = super().create(vals_list)
        if not self.env.su and lines.filtered(lambda a: a.status != "new"):  # e.g. a default_status in the context
            raise AccessError(self.env._("A new approver starts without a decision."))
        if not self.env.su:
            lines._check_not_requester()
        lines.request_id.filtered(lambda r: r.state == "pending")._update_state()
        return lines

    def _check_not_requester(self):
        """A requester never decides on their own request (security audit 2026-12-26)."""
        if self.filtered(lambda a: a.user_id == a.request_id.request_owner_id):
            raise UserError(self.env._("The requester cannot be an approver of their own request."))

    def write(self, vals):
        if not self.env.su and DECISION_FIELDS & set(vals):
            raise AccessError(self.env._("An approver's decision is set by the approve and refuse actions only."))
        if {"user_id", "level", "required"} & set(vals) and not self.env.su:
            if self.filtered(lambda a: a.status in ("approved", "refused")):
                raise UserError(self.env._("An approver who has decided cannot be changed."))
            if not self.env.user.has_group("athera_approvals.group_manager") and self.filtered(
                lambda a: a.from_category and a.required
            ):
                raise UserError(self.env._("A required approver of the type cannot be changed."))
        res = super().write(vals)
        if "user_id" in vals and not self.env.su:
            self._check_not_requester()
        return res

    @api.ondelete(at_uninstall=False)
    def _unlink_check(self):
        if self.env.su:
            return
        if self.filtered(lambda a: a.status in ("approved", "refused")):
            raise UserError(self.env._("An approver who has decided cannot be removed."))
        if not self.env.user.has_group("athera_approvals.group_manager") and self.filtered(
            lambda a: a.from_category and a.required
        ):
            raise UserError(self.env._("A required approver of the type cannot be removed."))
