from datetime import timedelta

from odoo import Command, api, fields, models
from odoo.exceptions import UserError

STATES = [("draft", "Quotation"), ("in_progress", "In Progress"), ("paused", "Paused"), ("closed", "Closed")]
UNPAID = ("not_paid", "partial")


class SaleOrder(models.Model):
    _inherit = "sale.order"

    athera_plan_id = fields.Many2one(
        "athera.recurring.plan",
        string="Recurring Plan",
        index="btree_not_null",
        tracking=True,
        domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]",
    )
    athera_change_type = fields.Selection(
        [("renewal", "Renewal"), ("change", "Change")], string="Subscription Change", copy=False, readonly=True
    )
    athera_origin_id = fields.Many2one(
        "sale.order", string="Original Subscription", copy=False, readonly=True, index="btree_not_null"
    )
    athera_change_order_ids = fields.One2many("sale.order", "athera_origin_id", string="Changes and Renewals")
    athera_change_count = fields.Integer(compute="_compute_athera_change_count")
    athera_is_subscription = fields.Boolean(
        string="Is Subscription", compute="_compute_athera_is_subscription", store=True, index=True
    )
    athera_state = fields.Selection(
        STATES,
        string="Subscription Status",
        compute="_compute_athera_state",
        store=True,
        readonly=True,
        copy=False,
        tracking=True,
        index=True,
    )
    athera_start_date = fields.Date(string="Start Date", tracking=True, copy=False)
    athera_anchor_date = fields.Date(string="Periods Counted From", copy=False, readonly=True)
    athera_period_count = fields.Integer(string="Periods Invoiced Since Anchor", copy=False, readonly=True)
    athera_next_invoice_date = fields.Date(
        string="Next Invoice", compute="_compute_athera_next_invoice_date", store=True, index="btree_not_null"
    )
    athera_end_date = fields.Date(string="End Date", tracking=True, copy=False)
    athera_close_date = fields.Date(string="Close Date", tracking=True, copy=False, readonly=True)
    athera_close_reason_id = fields.Many2one(
        "athera.recurring.close.reason", string="Close Reason", tracking=True, copy=False, readonly=True
    )
    athera_close_note = fields.Text(string="Close Note", copy=False, readonly=True)
    athera_renewed = fields.Boolean(string="Renewal Confirmed", copy=False, readonly=True)
    athera_company_currency_id = fields.Many2one(related="company_id.currency_id", string="Company Currency")
    athera_mrr = fields.Monetary(
        string="MRR",
        currency_field="athera_company_currency_id",
        compute="_compute_athera_mrr",
        store=True,
        help="Recurring lines, untaxed, converted to one month in company currency.",
    )
    athera_arr = fields.Monetary(
        string="ARR", currency_field="athera_company_currency_id", compute="_compute_athera_mrr", store=True
    )
    athera_log_ids = fields.One2many("athera.recurring.log", "order_id", string="MRR Log")
    athera_has_unpaid = fields.Boolean(
        string="Has Unpaid Invoices", compute="_compute_athera_has_unpaid", search="_search_athera_has_unpaid"
    )
    athera_renewal_soon = fields.Boolean(
        string="Renews in 30 Days", compute="_compute_athera_renewal_soon", search="_search_athera_renewal_soon"
    )

    # ------------------------------------------------------------------ computes

    @api.depends("athera_plan_id", "athera_change_type")
    def _compute_athera_is_subscription(self):
        for order in self:
            order.athera_is_subscription = bool(order.athera_plan_id) and order.athera_change_type != "change"

    @api.depends("athera_is_subscription", "state")
    def _compute_athera_state(self):
        for order in self:
            if not order.athera_is_subscription or order.state == "cancel":
                order.athera_state = False
            elif order.state == "sale":
                if order.athera_state in (False, "draft"):
                    order.athera_state = "in_progress"
            else:
                order.athera_state = "draft"

    @api.depends(
        "athera_anchor_date",
        "athera_period_count",
        "athera_plan_id.interval",
        "athera_plan_id.unit",
        "athera_plan_id.invoice_timing",
    )
    def _compute_athera_next_invoice_date(self):
        for order in self:
            if not order.athera_plan_id or not order.athera_anchor_date:
                order.athera_next_invoice_date = False
                continue
            start, end = order._athera_period_bounds(order.athera_period_count)
            order.athera_next_invoice_date = start if order.athera_plan_id.invoice_timing == "prepaid" else end

    @api.depends(
        "order_line.price_subtotal",
        "order_line.athera_is_recurring",
        "athera_plan_id.interval",
        "athera_plan_id.unit",
        "currency_id",
        "company_id",
    )
    def _compute_athera_mrr(self):
        today = fields.Date.context_today(self)
        for order in self:
            mrr = 0.0
            if order.athera_plan_id:
                total = sum(order.order_line.filtered("athera_is_recurring").mapped("price_subtotal"))
                company = order.company_id or self.env.company
                currency = order.currency_id or company.currency_id
                total = currency._convert(total, company.currency_id, company, today)
                mrr = company.currency_id.round(total / order.athera_plan_id._months_per_period())
            order.athera_mrr = mrr
            order.athera_arr = mrr * 12

    def _compute_athera_change_count(self):
        for order in self:
            order.athera_change_count = len(order.athera_change_order_ids)

    def _athera_unpaid_moves(self):
        return self.env["account.move"].search(
            [
                ("athera_subscription_id", "in", self.ids),
                ("move_type", "=", "out_invoice"),
                ("state", "=", "posted"),
                ("payment_state", "in", UNPAID),
            ]
        )

    def _compute_athera_has_unpaid(self):
        unpaid = self._athera_unpaid_moves().athera_subscription_id
        for order in self:
            order.athera_has_unpaid = order in unpaid

    def _search_athera_has_unpaid(self, operator, value):
        if operator not in ("in", "not in"):
            return NotImplemented
        orders = (
            self.env["account.move"]
            .search(
                [
                    ("athera_subscription_id", "!=", False),
                    ("move_type", "=", "out_invoice"),
                    ("state", "=", "posted"),
                    ("payment_state", "in", UNPAID),
                ]
            )
            .athera_subscription_id
        )
        positive = (operator == "in") == (True in value)
        return [("id", "in" if positive else "not in", orders.ids)]

    def _compute_athera_renewal_soon(self):
        limit = fields.Date.context_today(self) + timedelta(days=30)
        for order in self:
            order.athera_renewal_soon = bool(
                order.athera_state == "in_progress" and order.athera_end_date and order.athera_end_date <= limit
            )

    def _search_athera_renewal_soon(self, operator, value):
        if operator not in ("in", "not in"):
            return NotImplemented
        limit = fields.Date.context_today(self) + timedelta(days=30)
        domain = [
            ("athera_state", "=", "in_progress"),
            ("athera_end_date", "!=", False),
            ("athera_end_date", "<=", limit),
        ]
        return domain if (operator == "in") == (True in value) else ["!", *domain]

    # ------------------------------------------------------------------ periods

    def _athera_period_bounds(self, index):
        self.ensure_one()
        plan, anchor = self.athera_plan_id, self.athera_anchor_date
        return plan._period_start(anchor, index), plan._period_start(anchor, index + 1) - timedelta(days=1)

    def _athera_current_period(self, day):
        """Bounds of the period that contains `day` (counted from the anchor)."""
        self.ensure_one()
        index = 0
        while self.athera_plan_id._period_start(self.athera_anchor_date, index + 1) <= day:
            index += 1
        return self._athera_period_bounds(index)

    def _athera_limit_date(self):
        dates = [d for d in (self.athera_end_date, self.athera_close_date) if d]
        return min(dates) if dates else False

    # ------------------------------------------------------------------ confirm

    def _action_confirm(self):
        res = super()._action_confirm()
        today = fields.Date.context_today(self)
        subscriptions = self.filtered("athera_is_subscription")
        for order in subscriptions:
            plan = order.athera_plan_id
            order.athera_start_date = order.athera_start_date or today
            order.athera_anchor_date = order.athera_start_date
            order.athera_period_count = 0
            if plan.min_periods and not order.athera_end_date:
                order.athera_end_date = plan._period_start(order.athera_start_date, plan.min_periods) - timedelta(
                    days=1
                )
            order._athera_log("renewal" if order.athera_change_type == "renewal" else "new", order.athera_start_date)
            origin = order.athera_origin_id
            if order.athera_change_type == "renewal" and origin:
                origin.athera_renewed = True
                origin.message_post(body=self.env._("Renewed by %s.", order._get_html_link()))
        for change in self.filtered(lambda o: o.athera_change_type == "change" and o.athera_origin_id):
            change.athera_origin_id._athera_apply_change(change)
        subscriptions._athera_invoice_due()
        return res

    # ------------------------------------------------------------------ invoicing

    def _athera_invoice_due(self):
        """Make every period invoice that is due today or earlier (catches up missed periods)."""
        today = fields.Date.context_today(self)
        for order in self.filtered(lambda o: o.state == "sale" and o.athera_state == "in_progress"):
            moves = self.env["account.move"]
            limit = order._athera_limit_date()
            while order.athera_next_invoice_date and order.athera_next_invoice_date <= today:
                start, end = order._athera_period_bounds(order.athera_period_count)
                if limit and start > limit:
                    break
                moves |= order._athera_create_period_invoice(start, end, order.athera_next_invoice_date)
                order.athera_period_count += 1
            order._athera_finish_invoices(moves)

    def _athera_period_label(self, line, start, end):
        name = line.name or line.product_id.display_name
        return self.env._(
            "%(name)s — %(start)s to %(end)s", name=name, start=start.strftime("%d/%m/%Y"), end=end.strftime("%d/%m/%Y")
        )

    def _athera_deferred_values(self, start, end):
        """Period dates for `athera_account_deferred` when it is installed and configured (soft dependency)."""
        company = self.company_id
        if "athera_deferred_start_date" not in self.env["account.move.line"]._fields:
            return {}
        if not (company.athera_deferred_revenue_account_id and company.athera_deferred_journal_id):
            return {}
        return {"athera_deferred_start_date": start, "athera_deferred_end_date": end}

    def _athera_create_period_invoice(self, start, end, invoice_date):
        self.ensure_one()
        Line = self.env["account.move.line"].sudo()
        if Line.search_count(
            [
                ("athera_subscription_id", "=", self.id),
                ("athera_period_start", "=", start),
                ("parent_state", "!=", "cancel"),
            ],
            limit=1,
        ):
            return self.env["account.move"]
        recurring = self.order_line.filtered(lambda line: line.athera_is_recurring and line.product_uom_qty > 0)
        one_off = self._get_invoiceable_lines() - self.order_line.filtered("athera_is_recurring")
        if not recurring and not one_off.filtered(lambda line: not line.display_type):
            return self.env["account.move"]
        period = {"athera_subscription_id": self.id, "athera_period_start": start, "athera_period_end": end}
        commands = [
            Command.create(
                line._prepare_invoice_line(
                    quantity=line.product_uom_qty,
                    name=self._athera_period_label(line, start, end),
                    **period,
                    **self._athera_deferred_values(start, end),
                )
            )
            for line in recurring
        ]
        commands += [Command.create(line._prepare_invoice_line(athera_subscription_id=self.id)) for line in one_off]
        values = self._prepare_invoice()
        values.update({"invoice_date": invoice_date, "invoice_line_ids": commands})
        move = self._create_account_invoices([values])
        move.message_post_with_source(
            "mail.message_origin_link",
            render_values={"self": move, "origin": self},
            subtype_xmlid="mail.mt_note",
        )
        return move

    def _athera_finish_invoices(self, moves):
        if not moves:
            return
        self.ensure_one()
        mode = self.athera_plan_id.invoice_mode
        if mode in ("post", "send"):
            moves.action_post()
        if mode == "send":
            settings = {}
            if self.athera_plan_id.invoice_mail_template_id:
                settings["mail_template"] = self.athera_plan_id.invoice_mail_template_id
            for move in moves.filtered(lambda m: m.partner_id.email):
                self.env["account.move.send"]._generate_and_send_invoices(
                    move, allow_raising=False, allow_fallback_pdf=True, sending_methods=["email"], **settings
                )
        self.message_post(
            body=self.env._("Period invoices created: %s", ", ".join(moves.mapped(lambda m: m.name or m.display_name)))
        )

    def action_athera_invoice_now(self):
        self._athera_invoice_due()
        return self.action_view_invoice()

    # ------------------------------------------------------------------ log

    def _athera_log(self, event, date, close=False, keep=False):
        self.ensure_one()
        Log = self.env["athera.recurring.log"].sudo()
        last = Log.search([("order_id", "=", self.id)], order="date desc, id desc", limit=1)
        before = last.mrr_after if last else 0.0
        after = before if keep else 0.0 if close else self.athera_mrr
        return Log.create(
            {
                "order_id": self.id,
                "date": date,
                "event": event,
                "mrr_change": after - before,
                "mrr_after": after,
            }
        )

    # ------------------------------------------------------------------ state buttons

    def _athera_check_running(self, states=("in_progress",)):
        for order in self:
            if order.athera_state not in states:
                raise UserError(self.env._("%s is not a running subscription.", order.display_name))

    def action_athera_pause(self):
        self._athera_check_running()
        today = fields.Date.context_today(self)
        for order in self:
            order.athera_state = "paused"
            order._athera_log("pause", today, keep=True)

    def action_athera_resume(self):
        self._athera_check_running(("paused",))
        today = fields.Date.context_today(self)
        for order in self:
            order.athera_state = "in_progress"
            start, _end = order._athera_period_bounds(order.athera_period_count)
            if start < today:
                # The periods while paused are not invoiced: count again from today.
                order.athera_anchor_date = today
                order.athera_period_count = 0
            order._athera_log("resume", today, keep=True)
        self._athera_invoice_due()

    def action_athera_close_wizard(self):
        self._athera_check_running(("in_progress", "paused"))
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Close Subscription"),
            "res_model": "athera.recurring.close.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_order_id": self.id},
        }

    def _athera_close(self, date, reason, note=False):
        """Close now when `date` is today or earlier, else schedule the close for the daily job."""
        today = fields.Date.context_today(self)
        for order in self:
            if (
                order.athera_end_date
                and date < order.athera_end_date
                and not self.env.user.has_group("athera_sale_recurring.group_manager")
                and not self.env.su
            ):
                raise UserError(
                    self.env._(
                        "%(order)s has a minimum term until %(end)s. "
                        "Only a Subscriptions manager can close it earlier.",
                        order=order.display_name,
                        end=order.athera_end_date.strftime("%d/%m/%Y"),
                    )
                )
            order.write({"athera_close_date": date, "athera_close_reason_id": reason.id, "athera_close_note": note})
            if date <= today:
                order._athera_do_close()
            else:
                order.message_post(
                    body=self.env._(
                        "Closes on %(date)s: %(reason)s", date=date.strftime("%d/%m/%Y"), reason=reason.name
                    )
                )

    def _athera_do_close(self):
        renewed = self.env.ref("athera_sale_recurring.close_reason_renewed", raise_if_not_found=False)
        for order in self:
            order.athera_state = "closed"
            event = "renewal" if order.athera_close_reason_id == renewed else "churn"
            order._athera_log(event, order.athera_close_date, close=True)

    def action_athera_renew(self):
        """Renewal quotation: same plan and recurring lines, starting the day after the end date."""
        self._athera_check_running(("in_progress", "paused"))
        self.ensure_one()
        renewal = self._athera_make_change_order("renewal")
        return renewal._athera_open_form()

    def action_athera_change(self):
        self._athera_check_running(("in_progress",))
        self.ensure_one()
        change = self._athera_make_change_order("change")
        return change._athera_open_form()

    def _athera_make_change_order(self, kind):
        self.ensure_one()
        start = (
            self.athera_end_date + timedelta(days=1)
            if kind == "renewal" and self.athera_end_date
            else fields.Date.context_today(self)
        )
        lines = [
            Command.create(
                {
                    "product_id": line.product_id.id,
                    "name": line.name,
                    "product_uom_qty": line.product_uom_qty,
                    "product_uom_id": line.product_uom_id.id,
                    "price_unit": line.price_unit,
                    "technical_price_unit": line.technical_price_unit,
                    "discount": line.discount,
                    "tax_ids": [Command.set(line.tax_ids.ids)],
                }
            )
            for line in self.order_line.filtered(lambda line: line.athera_is_recurring and line.product_uom_qty > 0)
        ]
        return self.copy(
            {
                "athera_change_type": kind,
                "athera_origin_id": self.id,
                "athera_start_date": start,
                "order_line": lines,
                "origin": self.name,
            }
        )

    def _athera_open_form(self):
        self.ensure_one()
        return {"type": "ir.actions.act_window", "res_model": "sale.order", "res_id": self.id, "view_mode": "form"}

    def action_athera_view_changes(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("sale.action_quotations_with_onboarding")
        action.update(
            {
                "domain": [("athera_origin_id", "=", self.id)],
                "context": {"create": False},
                "view_mode": "list,form",
                "views": [(False, "list"), (False, "form")],
            }
        )
        return action

    # ------------------------------------------------------------------ upsell / downsell

    def _athera_apply_change(self, change):
        """Apply a confirmed change order: quantities per product become those of the change order."""
        self.ensure_one()
        today = fields.Date.context_today(self)
        mrr_before = self.athera_mrr
        wanted = {}
        for line in change.order_line.filtered("athera_is_recurring"):
            wanted.setdefault(line.product_id, []).append(line)
        current = self.order_line.filtered("athera_is_recurring")
        increases = []
        products = current.product_id
        for product in wanted:
            products |= product
        for product in products:
            new_lines = wanted.get(product, [])
            new_qty = sum(line.product_uom_qty for line in new_lines)
            old_lines = current.filtered(lambda line, product=product: line.product_id == product)
            delta = new_qty - sum(old_lines.mapped("product_uom_qty"))
            if not delta:
                continue
            if old_lines:
                target = old_lines[0]
                target.with_context(sale_write_from_compute=True).product_uom_qty = target.product_uom_qty + delta
            else:
                src = new_lines[0]
                target = self.env["sale.order.line"].create(
                    {
                        "order_id": self.id,
                        "product_id": product.id,
                        "name": src.name,
                        "product_uom_qty": delta,
                        "product_uom_id": src.product_uom_id.id,
                        "price_unit": src.price_unit,
                        "technical_price_unit": src.technical_price_unit,
                        "discount": src.discount,
                        "tax_ids": [Command.set(src.tax_ids.ids)],
                    }
                )
            if delta > 0:
                increases.append((target, delta))
        self._athera_log("expansion" if self.athera_mrr >= mrr_before else "contraction", today)
        self.message_post(body=self.env._("Changed by %s.", change._get_html_link()))
        if increases and self.athera_plan_id.invoice_timing == "prepaid" and self.athera_period_count:
            self._athera_prorate(increases, today)

    def _athera_prorate(self, increases, day):
        """One-off invoice for the added quantities, for the days left in the current (already invoiced) period."""
        start, end = self._athera_period_bounds(self.athera_period_count - 1)
        if not start <= day <= end:
            return
        ratio = ((end - day).days + 1) / ((end - start).days + 1)
        commands = [
            Command.create(
                line._prepare_invoice_line(
                    quantity=delta,
                    price_unit=line.price_unit * ratio,
                    name=self.env._(
                        "%(label)s (prorated %(days)s of %(total)s days)",
                        label=self._athera_period_label(line, day, end),
                        days=(end - day).days + 1,
                        total=(end - start).days + 1,
                    ),
                    athera_subscription_id=self.id,
                )
            )
            for line, delta in increases
        ]
        values = self._prepare_invoice()
        values.update({"invoice_date": day, "invoice_line_ids": commands})
        self._athera_finish_invoices(self._create_account_invoices([values]))

    # ------------------------------------------------------------------ daily job

    @api.model
    def _cron_athera_recurring(self):
        # The cron user often has no time zone; dates follow Indonesian time then, not UTC.
        self = self.with_context(tz=self.env.user.tz or "Asia/Jakarta")  # noqa: PLW0642
        today = fields.Date.context_today(self)
        running = self.search([("athera_state", "in", ("in_progress", "paused")), ("state", "=", "sale")])
        for order in running:
            plan = order.athera_plan_id
            # 1. Scheduled closes.
            if order.athera_close_date and order.athera_close_date <= today:
                order._athera_do_close()
                continue
            # 2. End of term.
            if order.athera_end_date and order.athera_end_date < today:
                if plan.renewal == "auto" and not order.athera_renewed:
                    while order.athera_end_date < today:
                        order.athera_end_date = plan._period_start(
                            order.athera_end_date + timedelta(days=1), plan.min_periods
                        ) - timedelta(days=1)
                    order._athera_log("renewal", today, keep=True)
                else:
                    reason = self.env.ref(
                        "athera_sale_recurring.close_reason_renewed"
                        if order.athera_renewed
                        else "athera_sale_recurring.close_reason_ended"
                    )
                    order.write({"athera_close_date": order.athera_end_date, "athera_close_reason_id": reason.id})
                    order._athera_do_close()
                    continue
            # 3. Manual renewal quotation before the end.
            if (
                plan.renewal == "manual"
                and order.athera_end_date
                and not order.athera_change_order_ids.filtered(
                    lambda o: o.athera_change_type == "renewal" and o.state != "cancel"
                )
                and order.athera_end_date - timedelta(days=plan.renewal_notice_days) <= today
            ):
                renewal = order._athera_make_change_order("renewal")
                order.message_post(body=self.env._("Renewal quotation %s created.", renewal._get_html_link()))
            # 4. Unpaid.
            if plan.auto_close_days:
                limit = today - timedelta(days=plan.auto_close_days)
                overdue = order._athera_unpaid_moves().filtered(
                    lambda m, limit=limit: m.invoice_date_due and m.invoice_date_due < limit
                )
                if overdue:
                    order.write(
                        {
                            "athera_close_date": today,
                            "athera_close_reason_id": self.env.ref("athera_sale_recurring.close_reason_unpaid").id,
                        }
                    )
                    order._athera_do_close()
                    continue
        # 5. Period invoices.
        running.filtered(lambda o: o.athera_state == "in_progress")._athera_invoice_due()

    # ------------------------------------------------------------------ portal

    def _athera_portal_close_date(self):
        """Customers close at the end of the current period, never inside the minimum term."""
        self.ensure_one()
        today = fields.Date.context_today(self)
        end = self._athera_current_period(today)[1]
        return max(end, self.athera_end_date) if self.athera_end_date else end

    def _athera_portal_can_close(self):
        self.ensure_one()
        return bool(
            self.athera_plan_id.portal_closable
            and self.athera_state in ("in_progress", "paused")
            and not self.athera_close_date
        )

    def _athera_portal_reasons(self):
        return self.env["athera.recurring.close.reason"].sudo().search([("portal_visible", "=", True)])
