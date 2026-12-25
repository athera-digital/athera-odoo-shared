from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from .depreciation import (
    BUILDINGS,
    FISCAL_GROUPS,
    FISCAL_MONTHS,
    METHODS,
    fiscal_year,
    month_end,
    month_index,
    schedule,
)


class AtheraAsset(models.Model):
    _name = "athera.asset"
    _description = "Fixed Asset"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "acquisition_date desc, id desc"
    _check_company_auto = True

    name = fields.Char(required=True, tracking=True)
    code = fields.Char(string="Reference", copy=False, readonly=True, default="/")
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company, readonly=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    category_id = fields.Many2one("athera.asset.category", required=True, check_company=True, tracking=True)
    partner_id = fields.Many2one("res.partner", string="Vendor")
    state = fields.Selection(
        [("draft", "Draft"), ("running", "Running"), ("closed", "Fully Depreciated"), ("disposed", "Disposed")],
        default="draft",
        required=True,
        readonly=True,
        copy=False,
        tracking=True,
    )
    acquisition_date = fields.Date(required=True, default=fields.Date.context_today, tracking=True)
    depreciation_start = fields.Date(
        compute="_compute_depreciation_start",
        store=True,
        readonly=False,
        required=True,
        precompute=True,
        help="First month of depreciation; PMK 72/2023: the month of acquisition, counted in full.",
    )
    original_value = fields.Monetary(string="Cost", required=True, tracking=True)
    salvage_value = fields.Monetary(help="Never depreciated (commercial board only; the fiscal value is 0).")
    value = fields.Monetary(string="Gross Value", compute="_compute_values", store=True)
    fiscal_value = fields.Monetary(string="Fiscal Cost", compute="_compute_values", store=True)
    method = fields.Selection(
        METHODS, compute="_compute_method", store=True, readonly=False, required=True, precompute=True
    )
    months = fields.Integer(
        string="Useful Life (months)", compute="_compute_months", store=True, readonly=False, precompute=True
    )
    fiscal_group = fields.Selection(
        FISCAL_GROUPS, compute="_compute_fiscal_group", store=True, readonly=False, precompute=True
    )
    fiscal_method = fields.Selection(
        METHODS, compute="_compute_fiscal_method", store=True, readonly=False, precompute=True
    )
    fiscal_months = fields.Integer(
        string="Fiscal Useful Life (months)",
        compute="_compute_fiscal_months",
        store=True,
        readonly=False,
        precompute=True,
        help="From the fiscal group; a permanent building may use its real useful life above 20 years "
        "(PMK 72/2023 Pasal 6).",
    )
    opening_date = fields.Date(
        string="Opening Depreciation Up To",
        help="For an asset taken over from earlier books: the opening depreciation below covers the months up to "
        "this date; the board starts in the next month.",
    )
    opening_depreciation = fields.Monetary(string="Opening Accumulated Depreciation")
    fiscal_opening_depreciation = fields.Monetary(string="Opening Fiscal Depreciation")
    depreciated_amount = fields.Monetary(string="Accumulated Depreciation", compute="_compute_depreciated", store=True)
    book_value = fields.Monetary(compute="_compute_depreciated", store=True)
    line_ids = fields.One2many("athera.asset.line", "asset_id", string="Depreciation Board")
    fiscal_line_ids = fields.One2many("athera.asset.fiscal.line", "asset_id", string="Fiscal Schedule")
    change_ids = fields.One2many("athera.asset.change", "asset_id", string="Value Changes")
    change_count = fields.Integer(compute="_compute_counts")
    move_ids = fields.One2many("account.move", "athera_asset_id", string="Journal Entries")
    move_count = fields.Integer(compute="_compute_counts")
    bill_move_id = fields.Many2one(
        "account.move", string="Vendor Bill", readonly=True, copy=False, index="btree_not_null"
    )
    bill_line_id = fields.Many2one("account.move.line", string="Bill Line", readonly=True, copy=False)
    disposal_date = fields.Date(readonly=True, copy=False)
    disposal_move_id = fields.Many2one("account.move", string="Disposal Entry", readonly=True, copy=False)
    sale_invoice_id = fields.Many2one("account.move", string="Sale Invoice", readonly=True, copy=False)
    note = fields.Html()

    _value_positive = models.Constraint("CHECK(original_value > 0)", "The cost must be positive.")

    @api.depends("acquisition_date")
    def _compute_depreciation_start(self):
        for rec in self:
            if rec.acquisition_date:
                rec.depreciation_start = rec.acquisition_date.replace(day=1)

    @api.depends("category_id")
    def _compute_method(self):
        for rec in self:
            rec.method = rec.category_id.method or rec.method or "linear"

    @api.depends("category_id")
    def _compute_months(self):
        for rec in self:
            rec.months = rec.category_id.months or rec.months

    @api.depends("category_id")
    def _compute_fiscal_group(self):
        for rec in self:
            rec.fiscal_group = rec.category_id.fiscal_group or rec.fiscal_group or "g1"

    @api.depends("fiscal_group", "category_id")
    def _compute_fiscal_method(self):
        for rec in self:
            rec.fiscal_method = "linear" if rec.fiscal_group in BUILDINGS else (rec.category_id.method or "linear")

    @api.depends("fiscal_group")
    def _compute_fiscal_months(self):
        for rec in self:
            rec.fiscal_months = FISCAL_MONTHS.get(rec.fiscal_group, 0)

    @api.depends("original_value", "change_ids.change_type", "change_ids.amount")
    def _compute_values(self):
        for rec in self:
            capitalised = sum(rec.change_ids.filtered(lambda c: c.change_type == "capitalize").mapped("amount"))
            revalued = sum(rec.change_ids.filtered(lambda c: c.change_type == "revalue").mapped("amount"))
            rec.value = rec.original_value + capitalised + revalued
            rec.fiscal_value = rec.original_value + capitalised

    @api.depends("value", "opening_depreciation", "line_ids.amount", "line_ids.move_id", "change_ids.amount")
    def _compute_depreciated(self):
        for rec in self:
            posted = sum(rec.line_ids.filtered("move_id").mapped("amount"))
            impaired = sum(rec.change_ids.filtered(lambda c: c.change_type == "impair").mapped("amount"))
            rec.depreciated_amount = rec.opening_depreciation + posted + impaired
            rec.book_value = rec.value - rec.depreciated_amount

    def _compute_counts(self):
        for rec in self:
            rec.move_count = len(rec.move_ids)
            rec.change_count = len(rec.change_ids)

    @api.constrains("salvage_value", "original_value", "fiscal_group", "fiscal_method", "months", "fiscal_months")
    def _check_values(self):
        for rec in self:
            if rec.salvage_value < 0 or rec.salvage_value >= rec.original_value:
                raise ValidationError(self.env._("The salvage value must be below the cost."))
            if rec.fiscal_group in BUILDINGS and rec.fiscal_method != "linear":
                raise ValidationError(
                    self.env._("Buildings are depreciated for tax with the straight-line method only.")
                )
            if rec.fiscal_group == "building" and rec.fiscal_months < FISCAL_MONTHS["building"]:
                raise ValidationError(self.env._("A permanent building has a fiscal useful life of at least 20 years."))
            if rec.months <= 0 or (rec.fiscal_group != "none" and rec.fiscal_months <= 0):
                raise ValidationError(self.env._("The useful life must be at least one month."))

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and (
            any(vals.get("state", "draft") != "draft" for vals in vals_list)
            or self.env.context.get("default_state", "draft") != "draft"
        ):
            raise AccessError(self.env._("The status is changed by the action buttons only."))
        for vals in vals_list:
            if vals.get("code", "/") == "/":
                vals["code"] = self.env["ir.sequence"].next_by_code("athera.asset") or "/"
        return super().create(vals_list)

    def write(self, vals):
        if "state" in vals and not self.env.su:
            raise AccessError(self.env._("The status is changed by the action buttons only."))
        return super().write(vals)

    @api.depends("code", "name")
    def _compute_display_name(self):
        for rec in self:
            rec.display_name = f"[{rec.code}] {rec.name}" if rec.code and rec.code != "/" else rec.name

    @api.ondelete(at_uninstall=False)
    def _unlink_only_draft(self):
        if any(rec.state != "draft" for rec in self) and not self.env.context.get("athera_asset_force_unlink"):
            raise UserError(self.env._("Only draft assets can be deleted."))

    # ------------------------------------------------------------------
    # Workflow
    # ------------------------------------------------------------------
    def _check_group(self, group="athera_asset.group_user"):
        if not self.env.su and not self.env.user.has_group(group):
            raise UserError(self.env._("You are not allowed to do this on assets."))

    def action_confirm(self):
        self._check_group()
        for rec in self.filtered(lambda r: r.state == "draft"):
            missing = rec.category_id.missing_accounts()
            if missing:
                raise UserError(
                    self.env._(
                        "Category %(category)s needs: %(missing)s.",
                        category=rec.category_id.display_name,
                        missing=", ".join(missing),
                    )
                )
            rec.sudo().state = "running"
            rec._rebuild()
        return True

    def action_set_draft(self):
        self._check_group("athera_asset.group_manager")
        for rec in self:
            if rec.state != "running" or rec.line_ids.filtered("move_id") or rec.change_ids:
                raise UserError(self.env._("Only a running asset without posted entries can go back to draft."))
            rec.line_ids.unlink()
            rec.fiscal_line_ids.unlink()
            rec.sudo().state = "draft"
        return True

    def action_post_due(self):
        self._check_group()
        self.line_ids.filtered(lambda line: not line.move_id and line.date <= fields.Date.context_today(self))._post()
        return True

    @api.model
    def _cron_post_due(self):
        lines = self.env["athera.asset.line"].search(
            [
                ("move_id", "=", False),
                ("date", "<=", fields.Date.context_today(self)),
                ("asset_id.state", "=", "running"),
            ]
        )
        lines._post()

    def _close_if_done(self):
        for rec in self.filtered(lambda r: r.state == "running"):
            if not rec.line_ids.filtered(lambda line: not line.move_id):
                rec.sudo().state = "closed"

    def _post_before(self, month):
        """Post every unposted line of a month before ``month``; drop the rest."""
        self.ensure_one()
        lines = self.line_ids.filtered(lambda line: not line.move_id)
        lines.filtered(lambda line: month_index(line.date) < month)._post(close=False)
        self.line_ids.filtered(lambda line: not line.move_id).unlink()

    # ------------------------------------------------------------------
    # Schedules
    # ------------------------------------------------------------------
    def _round(self, amount):
        return self.currency_id.round(amount)

    def _last_fy_month(self):
        return int(self.company_id.fiscalyear_last_month)

    def _first_month(self, opening_date):
        first = month_index(self.depreciation_start)
        if opening_date:
            first = max(first, month_index(opening_date) + 1)
        return first

    def _rebuild(self):
        """Replace the unposted board lines from the month after the last posted one, then the fiscal schedule."""
        for rec in self:
            rec.line_ids.filtered(lambda line: not line.move_id).unlink()
            posted = rec.line_ids.filtered("move_id")
            first = rec._first_month(rec.opening_date)
            if posted:
                first = max(first, max(month_index(d) for d in posted.mapped("date")) + 1)
            last = month_index(rec.depreciation_start) + rec.months - 1
            remaining = rec._round(rec.book_value - rec.salvage_value)
            rows = schedule(first, last, remaining, rec.method, rec.months, rec._last_fy_month(), rec._round)
            if not rows and remaining > 0 and first > last:
                rows = [(first, remaining)]  # life ended before the restart: depreciate the rest at once
            rec.env["athera.asset.line"].create(
                [{"asset_id": rec.id, "date": month_end(index), "amount": amount} for index, amount in rows]
            )
            rec._rebuild_fiscal()
            rec._close_if_done()

    def _fiscal_rows(self, until=None):
        """Fiscal monthly amounts ``[(month, amount)]`` before month ``until`` and the fiscal book value left.

        A capitalised change adds to the fiscal book value in its month; the rest is depreciated from there.
        """
        self.ensure_one()
        if self.fiscal_group == "none":
            return [], 0.0
        last = month_index(self.depreciation_start) + self.fiscal_months - 1
        value = self._round(self.original_value - self.fiscal_opening_depreciation)
        first = self._first_month(self.opening_date)
        events = sorted(
            (month_index(change.date), change.amount)
            for change in self.change_ids
            if change.change_type == "capitalize"
        )
        rows = []
        for event_month, added in [*events, (None, 0.0)]:
            stop = last + 1 if event_month is None else event_month
            if until is not None:
                stop = min(stop, until)
            part = schedule(
                first, last, value, self.fiscal_method, self.fiscal_months, self._last_fy_month(), self._round
            )
            part = [row for row in part if row[0] < stop]
            rows += part
            value = self._round(value - sum(amount for _month, amount in part))
            if event_month is None or (until is not None and event_month >= until):
                break
            value = self._round(value + added)
            first = max(first, event_month)
        if until is None and first > last and value > 0:
            rows.append((first, value))  # added after the life ended: deducted at once
            value = 0.0
        return rows, value

    def _rebuild_fiscal(self):
        for rec in self:
            rec.fiscal_line_ids.unlink()
            if rec.fiscal_group == "none" or rec.state == "draft":
                continue
            until = month_index(rec.disposal_date) if rec.disposal_date else None
            rows, _left = rec._fiscal_rows(until)
            last_fy = rec._last_fy_month()
            per_year = {}
            for month, amount in rows:
                per_year.setdefault(fiscal_year(month, last_fy), 0.0)
                per_year[fiscal_year(month, last_fy)] += amount
            commercial = {}
            for line in rec.line_ids:
                year = fiscal_year(month_index(line.date), last_fy)
                commercial[year] = commercial.get(year, 0.0) + line.amount
            years = set(per_year) | set(commercial)
            if rec.disposal_date:
                years.add(fiscal_year(month_index(rec.disposal_date), last_fy))
            opening = rec.fiscal_value - rec.fiscal_opening_depreciation
            capital = {}
            for change in rec.change_ids.filtered(lambda c: c.change_type == "capitalize"):
                year = fiscal_year(month_index(change.date), last_fy)
                capital[year] = capital.get(year, 0.0) + change.amount
            opening -= sum(capital.values())
            values = []
            for year in sorted(years):
                amount = rec._round(per_year.get(year, 0.0))
                added = capital.get(year, 0.0)
                closing = rec._round(opening + added - amount)
                row = {
                    "asset_id": rec.id,
                    "fiscal_year": year,
                    "opening_value": opening,
                    "added_value": added,
                    "amount": amount,
                    "closing_value": closing,
                    "commercial_amount": rec._round(commercial.get(year, 0.0)),
                }
                if rec.disposal_date and year == fiscal_year(month_index(rec.disposal_date), last_fy):
                    row["fiscal_disposal_value"] = closing
                    row["commercial_disposal_value"] = rec.book_value
                    row["closing_value"] = 0.0
                values.append(row)
                opening = row["closing_value"]
            rec.env["athera.asset.fiscal.line"].create(values)

    # ------------------------------------------------------------------
    # Entries
    # ------------------------------------------------------------------
    def _create_move(self, date, ref, lines):
        """Post an entry for this asset. ``lines`` = [(account, debit - credit, label)]."""
        self.ensure_one()
        move = (
            self.env["account.move"]
            .sudo()
            .create(
                {
                    "move_type": "entry",
                    "date": date,
                    "journal_id": self.category_id.journal_id.id,
                    "company_id": self.company_id.id,
                    "ref": ref,
                    "athera_asset_id": self.id,
                    "line_ids": [
                        (
                            0,
                            0,
                            {
                                "account_id": account.id,
                                "name": label,
                                "debit": max(balance, 0.0),
                                "credit": max(-balance, 0.0),
                                "partner_id": self.partner_id.id,
                            },
                        )
                        for account, balance, label in lines
                        if not self.currency_id.is_zero(balance)
                    ],
                }
            )
        )
        move.action_post()
        return move

    # ------------------------------------------------------------------
    # Buttons
    # ------------------------------------------------------------------
    def action_open_moves(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Journal Entries"),
            "res_model": "account.move",
            "view_mode": "list,form",
            "domain": [("athera_asset_id", "=", self.id)],
            "context": {"create": False},
        }

    def action_open_bill(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "account.move",
            "view_mode": "form",
            "res_id": self.bill_move_id.id,
        }

    def action_open_changes(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Value Changes"),
            "res_model": "athera.asset.change",
            "view_mode": "list,form",
            "domain": [("asset_id", "=", self.id)],
            "context": {"create": False},
        }

    def action_open_wizard(self, model, states=("running",)):
        self.ensure_one()
        self._check_group()
        if self.state not in states:
            raise UserError(self.env._("This asset cannot be changed or disposed in its current state."))
        return {
            "type": "ir.actions.act_window",
            "res_model": model,
            "view_mode": "form",
            "target": "new",
            "context": {"default_asset_id": self.id},
        }

    def action_dispose(self):
        return self.action_open_wizard("athera.asset.dispose", ("running", "closed"))

    def action_modify(self):
        return self.action_open_wizard("athera.asset.modify")
