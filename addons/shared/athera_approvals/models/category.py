from datetime import timedelta

from odoo import api, fields, models

FIELD_SETTING = [("required", "Required"), ("optional", "Optional"), ("no", "None")]
LATE_DAYS = 3


class AtheraApprovalCategory(models.Model):
    """Approval type: which fields a request asks for and who approves it."""

    _name = "athera.approval.category"
    _description = "Approval Type"
    _order = "sequence, name"

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    description = fields.Text(translate=True)
    color = fields.Integer()
    company_id = fields.Many2one("res.company", help="Empty: available in every company.")
    currency_id = fields.Many2one(
        "res.currency", compute="_compute_currency_id", help="Currency of the amounts on this type."
    )
    kind = fields.Selection(
        [("general", "General")],
        default="general",
        required=True,
        help="General: a request on its own. Other kinds come with add-on modules (purchase, payments).",
    )
    code = fields.Char(
        string="Reference Prefix", required=True, default="APR", help="Requests get <prefix>/<year>/0001."
    )
    sequence_id = fields.Many2one("ir.sequence", string="Reference Sequence", readonly=True, copy=False)

    has_partner = fields.Selection(FIELD_SETTING, string="Contact", default="no", required=True)
    has_date = fields.Selection(FIELD_SETTING, string="Date", default="no", required=True)
    has_period = fields.Selection(FIELD_SETTING, string="Period", default="no", required=True)
    has_amount = fields.Selection(FIELD_SETTING, string="Amount", default="no", required=True)
    has_quantity = fields.Selection(FIELD_SETTING, string="Quantity", default="no", required=True)
    has_reference = fields.Selection(FIELD_SETTING, string="External Reference", default="no", required=True)
    has_location = fields.Selection(FIELD_SETTING, string="Location", default="no", required=True)
    has_product = fields.Selection(FIELD_SETTING, string="Products", default="no", required=True)
    requirement_document = fields.Selection(
        [("required", "Required"), ("optional", "Optional")], string="Documents", default="optional", required=True
    )

    approver_ids = fields.One2many("athera.approval.category.approver", "category_id", string="Approvers", copy=True)
    approval_minimum = fields.Integer(string="Minimum Approvals", default=1, required=True)
    approval_mode = fields.Selection(
        [("ordered", "Level by level"), ("free", "Any order")],
        string="Approval Order",
        default="ordered",
        required=True,
        help="Level by level: approvers of level 2 get the request only after level 1 has approved.",
    )
    trigger_amount = fields.Monetary(
        string="Applies From Amount",
        currency_field="currency_id",
        help="Purchase-order and payment types: documents from this amount (company currency) need approval.",
    )
    minimum_warning = fields.Boolean(compute="_compute_minimum_warning")

    request_ids = fields.One2many("athera.approval.request", "category_id")
    to_review_count = fields.Integer(string="To Approve", compute="_compute_counts")
    my_pending_count = fields.Integer(string="My Waiting Requests", compute="_compute_counts")
    late_count = fields.Integer(string="Late", compute="_compute_counts")

    _code_set = models.Constraint("CHECK(code IS NOT NULL)", "A reference prefix is required.")
    _minimum_positive = models.Constraint("CHECK(approval_minimum >= 1)", "Minimum approvals must be at least 1.")

    @api.depends("company_id")
    def _compute_currency_id(self):
        for rec in self:
            rec.currency_id = (rec.company_id or self.env.company).currency_id

    @api.depends("approval_minimum", "approver_ids")
    def _compute_minimum_warning(self):
        for rec in self:
            rec.minimum_warning = rec.approval_minimum > len(rec.approver_ids)

    def _to_review_domain(self):
        return [
            ("category_id", "in", self.ids),
            ("state", "=", "pending"),
            ("approver_ids", "any", [("user_id", "=", self.env.uid), ("status", "=", "pending")]),
        ]

    def _my_pending_domain(self):
        return [("category_id", "in", self.ids), ("state", "=", "pending"), ("request_owner_id", "=", self.env.uid)]

    def _late_domain(self):
        limit = fields.Datetime.now() - timedelta(days=LATE_DAYS)
        return [("category_id", "in", self.ids), ("state", "=", "pending"), ("date_submitted", "<", limit)]

    @api.depends_context("uid")
    def _compute_counts(self):
        requests = self.env["athera.approval.request"]
        for rec in self:
            rec.to_review_count = requests.search_count(rec._to_review_domain())
            rec.my_pending_count = requests.search_count(rec._my_pending_domain())
            rec.late_count = requests.search_count(rec._late_domain())

    @api.onchange("kind")
    def _onchange_kind(self):
        """Hook for add-on kinds (set the fields that kind needs)."""

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._ensure_sequence()
        return records

    def write(self, vals):
        res = super().write(vals)
        if "code" in vals:
            for rec in self.filtered("sequence_id"):
                rec.sequence_id.sudo().prefix = rec._sequence_prefix()
        return res

    def _sequence_prefix(self):
        return f"{self.code}/%(year)s/"

    def _ensure_sequence(self):
        for rec in self.filtered(lambda r: not r.sequence_id):
            rec.sequence_id = (
                self.env["ir.sequence"]
                .sudo()
                .create(
                    {
                        "name": f"Approval {rec.name}",
                        "prefix": rec._sequence_prefix(),
                        "padding": 4,
                        "company_id": rec.company_id.id,
                    }
                )
            )

    def _window(self, name, domain, context=None):
        return {
            "type": "ir.actions.act_window",
            "name": name,
            "res_model": "athera.approval.request",
            "view_mode": "list,kanban,form,calendar,pivot,graph",
            "domain": domain,
            "context": context or {"create": False},
        }

    def action_new_request(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.name,
            "res_model": "athera.approval.request",
            "view_mode": "form",
            "context": {"default_category_id": self.id},
        }

    def action_open_to_review(self):
        self.ensure_one()
        return self._window(self.env._("To Approve"), self._to_review_domain())

    def action_open_my_pending(self):
        self.ensure_one()
        return self._window(self.env._("My Waiting Requests"), self._my_pending_domain())

    def action_open_late(self):
        self.ensure_one()
        return self._window(self.env._("Late Requests"), self._late_domain())

    def action_open_requests(self):
        self.ensure_one()
        return self._window(self.name, [("category_id", "=", self.id)], {"default_category_id": self.id})

    def _approver_vals(self, request):
        """Default approvers of this type for `request` (amount threshold applied). Add-ons extend the list."""
        self.ensure_one()
        amount = request._amount_company_currency()
        return [
            {"user_id": line.user_id.id, "level": line.level, "required": line.required, "from_category": True}
            for line in self.approver_ids
            if not line.amount_min or amount >= line.amount_min
        ]


class AtheraApprovalCategoryApprover(models.Model):
    _name = "athera.approval.category.approver"
    _description = "Approval Type Approver"
    _order = "level, sequence, id"

    category_id = fields.Many2one("athera.approval.category", required=True, ondelete="cascade", index=True)
    sequence = fields.Integer(default=10)
    user_id = fields.Many2one(
        "res.users", string="Approver", required=True, domain="[('share', '=', False)]", ondelete="cascade"
    )
    level = fields.Integer(default=1, required=True)
    required = fields.Boolean(help="This approver must approve; the minimum count alone is not enough.")
    currency_id = fields.Many2one(related="category_id.currency_id")
    amount_min = fields.Monetary(
        string="From Amount",
        currency_field="currency_id",
        help="The approver only joins requests whose amount (company currency) reaches this value. 0 = always.",
    )

    _user_unique = models.Constraint("UNIQUE(category_id, user_id)", "An approver can be listed once per type.")
    _level_positive = models.Constraint("CHECK(level >= 1)", "Level starts at 1.")
