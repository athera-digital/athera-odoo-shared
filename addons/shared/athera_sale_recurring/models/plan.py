from dateutil.relativedelta import relativedelta

from odoo import api, fields, models

MONTHS_PER_UNIT = {"week": 12 / 52, "month": 1, "year": 12}


class AtheraRecurringPlan(models.Model):
    _name = "athera.recurring.plan"
    _description = "Recurring Plan"
    _order = "sequence, id"

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one("res.company", help="Leave empty to use the plan in every company.")
    interval = fields.Integer(string="Every", default=1, required=True)
    unit = fields.Selection([("week", "Weeks"), ("month", "Months"), ("year", "Years")], default="month", required=True)
    invoice_timing = fields.Selection(
        [("prepaid", "In Advance (prepaid)"), ("postpaid", "At Period End (postpaid)")],
        default="prepaid",
        required=True,
        help="Prepaid: each period is invoiced on its first day. Postpaid: on its last day.",
    )
    invoice_mode = fields.Selection(
        [("draft", "Draft"), ("post", "Post"), ("send", "Post and Send by E-mail")],
        default="send",
        required=True,
    )
    min_periods = fields.Integer(string="Minimum Term (periods)", help="0 = open-ended: no end date, no renewal.")
    renewal = fields.Selection(
        [("auto", "Automatic"), ("manual", "Manual (renewal quotation)")], default="auto", required=True
    )
    renewal_notice_days = fields.Integer(string="Renewal Quotation (days before end)", default=14)
    auto_close_days = fields.Integer(
        string="Close After Unpaid (days)", help="Close when an invoice is overdue this many days. 0 = never."
    )
    portal_closable = fields.Boolean(string="Customer May Close in Portal")
    invoice_mail_template_id = fields.Many2one(
        "mail.template",
        string="Invoice E-mail",
        domain=[("model", "=", "account.move")],
        help="Leave empty to use the standard invoice e-mail.",
    )
    sale_order_template_id = fields.Many2one("sale.order.template", string="Quotation Template")
    price_ids = fields.One2many("athera.recurring.price", "plan_id", string="Prices")
    subscription_ids = fields.One2many("sale.order", "athera_plan_id", string="Subscriptions")
    subscription_count = fields.Integer(compute="_compute_counts")
    product_count = fields.Integer(compute="_compute_counts")
    period_label = fields.Char(compute="_compute_period_label")

    _interval_positive = models.Constraint("CHECK(interval > 0)", "The period must be at least 1.")
    _min_periods_positive = models.Constraint("CHECK(min_periods >= 0)", "The minimum term cannot be negative.")

    @api.depends("interval", "unit")
    def _compute_period_label(self):
        units = dict(self._fields["unit"]._description_selection(self.env))
        for plan in self:
            plan.period_label = f"{plan.interval} {units.get(plan.unit, '')}"

    def _compute_counts(self):
        subs = dict(
            self.env["sale.order"]._read_group(
                [("athera_plan_id", "in", self.ids), ("athera_is_subscription", "=", True), ("state", "=", "sale")],
                ["athera_plan_id"],
                ["__count"],
            )
        )
        prices = dict(
            self.env["athera.recurring.price"]._read_group(
                [("plan_id", "in", self.ids)], ["plan_id"], ["product_tmpl_id:count_distinct"]
            )
        )
        for plan in self:
            plan.subscription_count = subs.get(plan, 0)
            plan.product_count = prices.get(plan, 0)

    def _delta(self, periods=1):
        self.ensure_one()
        return relativedelta(**{f"{self.unit}s": self.interval * periods})

    def _period_start(self, anchor, index):
        """Start of period `index` (0-based), always counted from the anchor so 31 Jan → 28 Feb → 31 Mar."""
        return anchor + self._delta(index)

    def _months_per_period(self):
        self.ensure_one()
        return MONTHS_PER_UNIT[self.unit] * self.interval

    def action_view_subscriptions(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("athera_sale_recurring.action_subscriptions")
        action["domain"] = [("athera_plan_id", "=", self.id), ("athera_is_subscription", "=", True)]
        action["context"] = {"default_athera_plan_id": self.id}
        return action

    def action_view_products(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Recurring Products"),
            "res_model": "product.template",
            "view_mode": "list,form",
            "domain": [("id", "in", self.price_ids.product_tmpl_id.ids)],
        }


class AtheraRecurringPrice(models.Model):
    _name = "athera.recurring.price"
    _description = "Recurring Price"
    _order = "product_tmpl_id, plan_id"

    product_tmpl_id = fields.Many2one(
        "product.template", string="Product", required=True, ondelete="cascade", index=True
    )
    plan_id = fields.Many2one("athera.recurring.plan", string="Plan", required=True, ondelete="cascade")
    company_id = fields.Many2one(related="product_tmpl_id.company_id", store=True)
    currency_id = fields.Many2one("res.currency", required=True, default=lambda self: self.env.company.currency_id)
    price = fields.Monetary(required=True, help="Price for one period of the plan, before taxes.")

    _plan_unique = models.Constraint("UNIQUE(product_tmpl_id, plan_id)", "A product has one price per plan.")


class AtheraRecurringCloseReason(models.Model):
    _name = "athera.recurring.close.reason"
    _description = "Subscription Close Reason"
    _order = "sequence, id"

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    portal_visible = fields.Boolean(
        string="Customer Can Pick", default=True, help="Shown in the portal when a customer closes a subscription."
    )
