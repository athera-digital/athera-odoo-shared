from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

STATES = [
    ("new", "Draft"),
    ("pending", "Waiting"),
    ("approved", "Approved"),
    ("refused", "Refused"),
    ("cancel", "Cancelled"),
]
CHECKED_FIELDS = {
    "has_partner": "partner_id",
    "has_date": "date",
    "has_amount": "amount",
    "has_quantity": "quantity",
    "has_reference": "reference",
    "has_location": "location",
    "has_product": "product_line_ids",
}
TODO = "mail.mail_activity_data_todo"
# Set only by the request's own actions (with sudo); a direct write over RPC would skip the approval rules.
DECISION_FIELDS = {"state", "date_submitted", "date_decided", "refuse_reason"}


class AtheraApprovalRequest(models.Model):
    _name = "athera.approval.request"
    _description = "Approval Request"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "id desc"
    _check_company_auto = True

    name = fields.Char(string="Reference", default="/", readonly=True, copy=False, tracking=True)
    subject = fields.Char(required=True, tracking=True)
    active = fields.Boolean(default=True)
    category_id = fields.Many2one(
        "athera.approval.category", string="Type", required=True, index=True, tracking=True, check_company=True
    )
    kind = fields.Selection(related="category_id.kind")
    color = fields.Integer(related="category_id.color")
    request_owner_id = fields.Many2one(
        "res.users",
        string="Requested By",
        required=True,
        default=lambda self: self.env.user,
        domain="[('share', '=', False)]",
        tracking=True,
        index=True,
    )
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company, index=True)
    currency_id = fields.Many2one(
        "res.currency", required=True, default=lambda self: self.env.company.currency_id, tracking=True
    )
    description = fields.Html()
    state = fields.Selection(STATES, default="new", required=True, readonly=True, copy=False, tracking=True, index=True)
    date_submitted = fields.Datetime(readonly=True, copy=False)
    date_decided = fields.Datetime(string="Decided On", readonly=True, copy=False)
    days_to_decide = fields.Float(compute="_compute_days_to_decide", store=True, aggregator="avg")
    refuse_reason = fields.Text(readonly=True, copy=False)

    # Optional fields, shown per the type's settings.
    has_partner = fields.Selection(related="category_id.has_partner", string="Contact Setting")
    has_date = fields.Selection(related="category_id.has_date", string="Date Setting")
    has_period = fields.Selection(related="category_id.has_period", string="Period Setting")
    has_amount = fields.Selection(related="category_id.has_amount", string="Amount Setting")
    has_quantity = fields.Selection(related="category_id.has_quantity", string="Quantity Setting")
    has_reference = fields.Selection(related="category_id.has_reference", string="Reference Setting")
    has_location = fields.Selection(related="category_id.has_location", string="Location Setting")
    has_product = fields.Selection(related="category_id.has_product", string="Products Setting")
    requirement_document = fields.Selection(related="category_id.requirement_document", string="Documents Setting")
    partner_id = fields.Many2one("res.partner", string="Contact", check_company=True)
    date = fields.Datetime()
    date_start = fields.Datetime(string="Period From")
    date_end = fields.Datetime(string="Period To")
    amount = fields.Monetary(tracking=True)
    quantity = fields.Float()
    reference = fields.Char(string="External Reference")
    location = fields.Char()
    product_line_ids = fields.One2many("athera.approval.product.line", "request_id", string="Products", copy=True)
    attachment_count = fields.Integer(string="Documents", compute="_compute_attachment_count")

    approver_ids = fields.One2many("athera.approval.approver", "request_id", string="Approvers")
    approval_minimum = fields.Integer(related="category_id.approval_minimum")
    approval_mode = fields.Selection(related="category_id.approval_mode")
    approved_count = fields.Integer(compute="_compute_approval_status")
    current_level = fields.Integer(compute="_compute_approval_status")
    user_status = fields.Selection(
        [("new", "Waiting for turn"), ("pending", "To approve"), ("approved", "Approved"), ("refused", "Refused")],
        compute="_compute_user_status",
        help="Your own decision on this request.",
    )
    is_manager = fields.Boolean(compute="_compute_user_status")

    _period_order = models.Constraint(
        "CHECK(date_start IS NULL OR date_end IS NULL OR date_start <= date_end)",
        "The period must end after it starts.",
    )

    @api.depends("date_submitted", "date_decided")
    def _compute_days_to_decide(self):
        for rec in self:
            span = rec.date_submitted and rec.date_decided and rec.date_decided - rec.date_submitted
            rec.days_to_decide = span.total_seconds() / 86400 if span else 0.0

    def _compute_attachment_count(self):
        groups = self.env["ir.attachment"]._read_group(
            [("res_model", "=", self._name), ("res_id", "in", self.ids)], ["res_id"], ["__count"]
        )
        counts = dict(groups)
        for rec in self:
            rec.attachment_count = counts.get(rec.id, 0)

    @api.depends("approver_ids.status", "approver_ids.level")
    def _compute_approval_status(self):
        for rec in self:
            rec.approved_count = len(rec.approver_ids.filtered(lambda a: a.status == "approved"))
            pending = rec.approver_ids.filtered(lambda a: a.status == "pending")
            rec.current_level = min(pending.mapped("level"), default=0)

    @api.depends_context("uid")
    @api.depends("approver_ids.status", "approver_ids.user_id")
    def _compute_user_status(self):
        manager = self.env.user.has_group("athera_approvals.group_manager")
        for rec in self:
            mine = rec.approver_ids.filtered(lambda a: a.user_id == self.env.user)[:1]
            rec.user_status = mine.status if mine.status in ("new", "pending", "approved", "refused") else False
            rec.is_manager = manager

    def _amount_company_currency(self):
        self.ensure_one()
        return self.currency_id._convert(
            self.amount, self.company_id.currency_id, self.company_id, fields.Date.context_today(self)
        )

    @api.onchange("category_id")
    def _onchange_category_id(self):
        if self.category_id.company_id:
            self.company_id = self.category_id.company_id

    # --- workflow -------------------------------------------------------------------------------------------------

    def _check_submit(self):
        self.ensure_one()
        category = self.category_id
        missing = [
            self._fields[fname].get_description(self.env)["string"]
            for setting, fname in CHECKED_FIELDS.items()
            if category[setting] == "required" and not self[fname]
        ]
        if category.has_period == "required" and not (self.date_start and self.date_end):
            missing.append(self.env._("Period"))
        if missing:
            raise UserError(self.env._("Please fill in: %(fields)s.", fields=", ".join(missing)))
        if category.requirement_document == "required" and not self.attachment_count:
            raise UserError(self.env._("This type needs at least one document: attach it before submitting."))

    def action_submit(self):
        for rec in self:
            if rec.state != "new":
                continue
            rec._check_submit()
            rec._add_category_approvers()
            if not rec.approver_ids:
                raise UserError(self.env._("No approver: add one, or ask a manager to set approvers on the type."))
            if len(rec.approver_ids) < rec.approval_minimum:
                raise UserError(
                    self.env._(
                        "This type needs %(minimum)s approvals but the request has %(count)s approvers.",
                        minimum=rec.approval_minimum,
                        count=len(rec.approver_ids),
                    )
                )
            if rec.name == "/":
                rec.name = rec.category_id.sudo().sequence_id.next_by_id()
            rec.approver_ids.sudo().write({"status": "new", "date_decided": False})
            rec.sudo().write({"state": "pending", "date_submitted": fields.Datetime.now(), "date_decided": False})
            rec._update_state()
        return True

    def _add_category_approvers(self):
        """Approvers of the type (amount threshold applied); an approver added by hand keeps their line."""
        self.ensure_one()
        present = {a.user_id.id: a for a in self.approver_ids}
        create = []
        for vals in self.category_id._approver_vals(self):
            if vals["user_id"] == self.request_owner_id.id:  # never the requester's own approval
                continue
            line = present.get(vals["user_id"])
            if line:
                line.sudo().write(
                    {
                        "level": min(line.level, vals["level"]),
                        "required": line.required or vals["required"],
                        "from_category": True,
                    }
                )
            else:
                present[vals["user_id"]] = True
                create.append({**vals, "request_id": self.id})
        self.env["athera.approval.approver"].sudo().create(create)

    def _levels(self):
        return sorted(set(self.approver_ids.mapped("level")))

    def _level_done(self, lines):
        required = lines.filtered("required")
        if required:
            return all(a.status == "approved" for a in required)
        return any(a.status == "approved" for a in lines)

    def _update_state(self):
        """Give the turn to the right approvers and decide the request once the rules are met."""
        for rec in self.filtered(lambda r: r.state == "pending"):
            approvers = rec.approver_ids.sudo()
            undecided = approvers.filtered(lambda a: a.status in ("new", "pending"))
            if rec.approval_mode == "free":
                active_level = None
            else:
                active_level = next(
                    (
                        lvl
                        for lvl in rec._levels()
                        if not rec._level_done(approvers.filtered(lambda a, lvl=lvl: a.level == lvl))
                    ),
                    None,
                )
            for line in undecided:
                status = "pending" if active_level is None or line.level <= active_level else "new"
                if line.status != status:
                    line.status = status
            rec._sync_activities()
            required_ok = all(a.status == "approved" for a in approvers.filtered("required"))
            levels_ok = rec.approval_mode == "free" or active_level is None
            if required_ok and levels_ok and rec.approved_count >= rec.approval_minimum:
                rec._set_approved()

    def _sync_activities(self):
        self.ensure_one()
        approvers = self.approver_ids.sudo()
        if self.state != "pending":
            self.sudo().activity_unlink([TODO], only_automated=False)
            return
        for line in approvers:
            has = self.sudo().activity_search([TODO], user_id=line.user_id.id, only_automated=False)
            if line.status == "pending" and not has:
                self.sudo().activity_schedule(
                    TODO,
                    user_id=line.user_id.id,
                    summary=self.env._("Approval needed: %(subject)s", subject=self.subject),
                )
            elif line.status != "pending" and has:
                has.unlink()

    def _set_approved(self, forced=False):
        self.ensure_one()
        self.sudo().write({"state": "approved", "date_decided": fields.Datetime.now()})
        self.approver_ids.sudo().filtered(lambda a: a.status in ("new", "pending")).status = "cancel"
        self._sync_activities()
        if forced:
            self.message_post(body=self.env._("Approved by force by %(user)s.", user=self.env.user.name))
        self._on_approved()

    def _on_approved(self):
        """Hook for add-on modules (approve the purchase order, allow the payment, …)."""

    def _on_refused(self):
        """Hook for add-on modules."""

    def _my_approver(self, statuses):
        self.ensure_one()
        line = self.approver_ids.filtered(lambda a: a.user_id == self.env.user and a.status in statuses)[:1]
        if not line:
            raise UserError(self.env._("It is not your turn to decide on %(name)s.", name=self.name))
        return line

    def action_approve(self):
        for rec in self:
            if rec.state != "pending":
                raise UserError(self.env._("Only waiting requests can be approved."))
            if rec.request_owner_id == self.env.user:
                raise UserError(self.env._("The requester cannot approve their own request."))
            line = rec._my_approver(("pending",))
            line.sudo().write({"status": "approved", "date_decided": fields.Datetime.now()})
            rec.message_post(body=self.env._("Approved by %(user)s.", user=self.env.user.name))
            rec._update_state()
        return True

    def action_open_refuse(self):
        self.ensure_one()
        self._my_approver(("pending",))
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Refuse"),
            "res_model": "athera.approval.refuse",
            "view_mode": "form",
            "target": "new",
            "context": {"default_request_id": self.id},
        }

    def _refuse(self, reason):
        self.ensure_one()
        if self.state != "pending":
            raise UserError(self.env._("Only waiting requests can be refused."))
        if not (reason or "").strip():
            raise UserError(self.env._("Please give a reason for the refusal."))
        line = self._my_approver(("pending",))
        line.sudo().write({"status": "refused", "date_decided": fields.Datetime.now()})
        self.sudo().write({"state": "refused", "refuse_reason": reason, "date_decided": fields.Datetime.now()})
        self._sync_activities()
        self.message_post(body=self.env._("Refused by %(user)s: %(reason)s", user=self.env.user.name, reason=reason))
        self._on_refused()

    def action_withdraw(self):
        """Undo my own decision while the request is still waiting."""
        for rec in self:
            if rec.state != "pending":
                raise UserError(self.env._("A decision can only be withdrawn while the request is waiting."))
            line = rec._my_approver(("approved",))
            line.sudo().write({"status": "pending", "date_decided": False})
            rec.message_post(body=self.env._("%(user)s withdrew their approval.", user=self.env.user.name))
            rec._update_state()
        return True

    def _check_owner_or_manager(self):
        manager = self.env.user.has_group("athera_approvals.group_manager")
        for rec in self:
            if not manager and rec.request_owner_id != self.env.user:
                raise AccessError(self.env._("Only the requester or an approvals manager can do this."))

    def action_cancel(self):
        self._check_owner_or_manager()
        for rec in self:
            if rec.state not in ("new", "pending"):
                raise UserError(self.env._("Only draft or waiting requests can be cancelled."))
            rec.sudo().write({"state": "cancel"})
            rec._sync_activities()
        return True

    def action_draft(self):
        self._check_owner_or_manager()
        for rec in self:
            if rec.state not in ("refused", "cancel"):
                raise UserError(self.env._("Only refused or cancelled requests go back to draft."))
            rec.approver_ids.sudo().write({"status": "new", "date_decided": False})
            rec.sudo().write({"state": "new", "refuse_reason": False, "date_submitted": False, "date_decided": False})
        return True

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and any(DECISION_FIELDS & set(vals) for vals in vals_list):
            raise AccessError(self.env._("The state of an approval request is set by its actions only."))
        records = super().create(vals_list)
        if not self.env.su and records.filtered(lambda r: r.state != "new"):  # e.g. a default_state in the context
            raise AccessError(self.env._("A new approval request starts as a draft."))
        return records

    def write(self, vals):
        if not self.env.su and DECISION_FIELDS & set(vals):
            raise AccessError(self.env._("The state of an approval request is set by its actions only."))
        res = super().write(vals)
        if "request_owner_id" in vals and not self.env.su:
            self.approver_ids._check_not_requester()
        return res

    def action_force_approve(self):
        if not self.env.user.has_group("athera_approvals.group_manager"):
            raise AccessError(self.env._("Only an approvals manager can force an approval."))
        for rec in self:
            if rec.state != "pending":
                raise UserError(self.env._("Only waiting requests can be approved."))
            rec._set_approved(forced=True)
        return True

    @api.ondelete(at_uninstall=False)
    def _unlink_only_draft(self):
        if any(rec.state not in ("new", "cancel") for rec in self):
            raise UserError(self.env._("Only draft or cancelled requests can be deleted; archive the others."))

    def action_open_attachments(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Documents"),
            "res_model": "ir.attachment",
            "view_mode": "kanban,list,form",
            "domain": [("res_model", "=", self._name), ("res_id", "=", self.id)],
            "context": {"default_res_model": self._name, "default_res_id": self.id},
        }

    @api.model
    def action_open_to_review(self):
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("To Approve"),
            "res_model": self._name,
            "view_mode": "list,kanban,form,calendar,pivot,graph",
            "context": {"search_default_to_review": 1, "create": False},
        }


class AtheraApprovalProductLine(models.Model):
    _name = "athera.approval.product.line"
    _description = "Approval Request Product"

    request_id = fields.Many2one("athera.approval.request", required=True, ondelete="cascade", index=True)
    company_id = fields.Many2one(related="request_id.company_id", store=True)
    product_id = fields.Many2one("product.product", required=True, check_company=True)
    description = fields.Char()
    quantity = fields.Float(default=1.0, digits="Product Unit", required=True)
    uom_id = fields.Many2one("uom.uom", string="Unit", required=True)

    @api.onchange("product_id")
    def _onchange_product_id(self):
        self.uom_id = self.product_id.uom_id

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get("uom_id") and vals.get("product_id"):
                vals["uom_id"] = self.env["product.product"].browse(vals["product_id"]).uom_id.id
        return super().create(vals_list)
