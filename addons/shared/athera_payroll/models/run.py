import csv
import io
from collections import defaultdict

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

RUN_STATES = [
    ("draft", "Draft"),
    ("computed", "Computed"),
    ("confirmed", "Confirmed"),
    ("paid", "Paid"),
    ("cancel", "Cancelled"),
]


class AtheraPayrollRun(models.Model):
    """A payroll run: every payslip of one company for one month (or one holiday allowance)."""

    _name = "athera.payroll.run"
    _description = "Payroll Run"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "date_from desc, id desc"
    _check_company_auto = True

    name = fields.Char(compute="_compute_name", store=True, readonly=False, required=True, precompute=True)
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company, index=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    run_type = fields.Selection(
        [("monthly", "Monthly"), ("thr", "Holiday Allowance")], required=True, default="monthly", readonly=True
    )
    date_from = fields.Date(
        string="Period Start", required=True, default=lambda self: fields.Date.context_today(self).replace(day=1)
    )
    date_to = fields.Date(
        string="Period End", compute="_compute_date_to", store=True, readonly=False, required=True, precompute=True
    )
    payment_date = fields.Date(compute="_compute_date_to", store=True, readonly=False, required=True, precompute=True)
    structure_id = fields.Many2one(
        "athera.payroll.structure",
        string="Structure (all payslips)",
        help="Empty: the structure of each contract.",
        check_company=True,
    )
    department_ids = fields.Many2many("hr.department", string="Departments", help="Empty: every department.")
    structure_type_ids = fields.Many2many("hr.payroll.structure.type", string="Structure Types")
    stage = fields.Selection(RUN_STATES[:3] + RUN_STATES[4:], default="draft", readonly=True, copy=False)
    state = fields.Selection(RUN_STATES, compute="_compute_state", store=True, tracking=True, index=True)
    slip_ids = fields.One2many("athera.payslip", "run_id", string="Payslips")
    slip_count = fields.Integer(compute="_compute_totals", store=True, string="Employees")
    gross = fields.Monetary(compute="_compute_totals", store=True)
    net = fields.Monetary(string="Net Pay", compute="_compute_totals", store=True)
    employer_cost = fields.Monetary(compute="_compute_totals", store=True)
    move_id = fields.Many2one("account.move", string="Journal Entry", readonly=True, copy=False)
    move_count = fields.Integer(compute="_compute_move_count")
    payment_count = fields.Integer(compute="_compute_payment_count")

    @api.depends("date_from", "run_type")
    def _compute_name(self):
        for rec in self:
            if rec.date_from:
                label = self.env._("Payroll") if rec.run_type == "monthly" else self.env._("Holiday Allowance")
                rec.name = f"{label} {rec.date_from.strftime('%m/%Y')}"

    @api.depends("date_from")
    def _compute_date_to(self):
        for rec in self:
            if rec.date_from:
                rec.date_to = rec.date_from + relativedelta(day=31)
                rec.payment_date = rec.date_to

    @api.depends("slip_ids.state", "slip_ids.net", "slip_ids.gross", "slip_ids.employer_cost")
    def _compute_totals(self):
        for rec in self:
            slips = rec.slip_ids.filtered(lambda s: s.state != "cancel")
            rec.slip_count = len(slips)
            rec.gross = sum(slips.mapped("gross"))
            rec.net = sum(slips.mapped("net"))
            rec.employer_cost = sum(slips.mapped("employer_cost"))

    @api.depends("stage", "slip_ids.state")
    def _compute_state(self):
        for rec in self:
            slips = rec.slip_ids.filtered(lambda s: s.state != "cancel")
            paid = rec.stage == "confirmed" and slips and all(s.state == "paid" for s in slips)
            rec.state = "paid" if paid else rec.stage

    def _compute_move_count(self):
        for rec in self:
            rec.move_count = len(rec._athera_moves())

    def _compute_payment_count(self):
        for rec in self:
            rec.payment_count = len(rec._athera_payments())

    def _athera_moves(self):
        return self.env["account.move"].search([("athera_payroll_run_id", "=", self.id)])

    def _athera_payments(self):
        lines = self.slip_ids.payable_line_id
        partials = lines.matched_debit_ids | lines.matched_credit_ids
        counterparts = partials.debit_move_id | partials.credit_move_id
        return counterparts.move_id.origin_payment_id

    # ----------------------------------------------------------------- workflow
    # Security audit 2026-12-26: `stage` moves only through the actions, which write it with sudo.
    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and (
            any(vals.get("stage", "draft") != "draft" for vals in vals_list)
            or self.env.context.get("default_stage", "draft") != "draft"
        ):
            raise AccessError(self.env._("The status is changed by the action buttons only."))
        return super().create(vals_list)

    def write(self, vals):
        if "stage" in vals and not self.env.su:
            raise AccessError(self.env._("The status is changed by the action buttons only."))
        return super().write(vals)

    def _athera_check_manager(self):
        if not self.env.su and not self.env.user.has_group("athera_payroll.group_manager"):
            raise AccessError(self.env._("Only payroll managers can do this."))

    def _athera_employee_domain(self):
        self.ensure_one()
        domain = [("company_id", "=", self.company_id.id)]
        if self.department_ids:
            domain.append(("department_id", "in", self.department_ids.ids))
        return domain

    def action_generate(self):
        """One payslip per employee in contract during the period."""
        for rec in self:
            if rec.stage != "draft":
                raise UserError(self.env._("Payslips are generated on a draft run."))
            employees = self.env["hr.employee"].search(rec._athera_employee_domain())
            versions = employees._get_versions_with_contract_overlap_with_period(rec.date_from, rec.date_to)
            if rec.structure_type_ids:
                versions = versions.filtered(lambda v, rec=rec: v.structure_type_id in rec.structure_type_ids)
            existing = rec.slip_ids.employee_id
            for employee in versions.employee_id - existing:
                self.env["athera.payslip"].create({"run_id": rec.id, "employee_id": employee.id})
        return True

    def action_compute(self):
        for rec in self:
            if rec.stage not in ("draft", "computed"):
                raise UserError(self.env._("Only draft or computed runs can be computed."))
            if not rec.slip_ids:
                rec.action_generate()
            rec.slip_ids.filtered(lambda s: s.stage != "cancel").action_compute()
            rec.sudo().stage = "computed"
        return True

    def action_draft(self):
        for rec in self:
            if rec.stage != "computed":
                raise UserError(self.env._("Only a computed run goes back to draft."))
            rec.slip_ids.filtered(lambda s: s.stage == "computed").sudo().write({"stage": "draft"})
            rec.sudo().stage = "draft"
        return True

    def action_confirm(self):
        """Lock the payslips and post one journal entry for the run."""
        self._athera_check_manager()
        for rec in self:
            if rec.stage != "computed":
                raise UserError(self.env._("Compute the run before confirming it."))
            slips = rec.slip_ids.filtered(lambda s: s.stage == "computed")
            if not slips:
                raise UserError(self.env._("There is no computed payslip to confirm."))
            move = rec._athera_create_move(slips)
            for slip in slips:
                slip.number = self.env["ir.sequence"].with_company(rec.company_id).next_by_code("athera.payslip")
            slips.sudo().write({"stage": "confirmed"})
            rec.sudo().write({"stage": "confirmed", "move_id": move.id})
        return True

    def action_cancel(self):
        self._athera_check_manager()
        for rec in self:
            if rec.state == "paid" or any(s.is_paid for s in rec.slip_ids):
                raise UserError(self.env._("Paid runs cannot be cancelled; unreconcile the payments first."))
            if rec.move_id and rec.move_id.state == "posted":
                rec.move_id._reverse_moves(
                    [{"date": fields.Date.context_today(self), "ref": self.env._("Reversal of %s", rec.name)}],
                    cancel=True,
                )
            rec.slip_ids.sudo().write({"stage": "cancel"})
            rec.sudo().stage = "cancel"
        return True

    # ------------------------------------------------------------- accounting
    def _athera_payable_account(self):
        account = self.company_id.athera_payroll_payable_account_id
        if not account:
            raise UserError(self.env._("Set the salary payable account in the payroll settings."))
        return account

    def _athera_move_lines(self, slips):
        """Journal items for the payslips: (aggregated cost/liability lines, payable line per payslip)."""
        company = self.company_id
        grouped = defaultdict(float)
        payable = []
        payable_account = self._athera_payable_account()
        for slip in slips:
            analytic = slip.department_id.sudo().athera_analytic_account_id
            for line in slip.line_ids:
                component = line.component_id.with_company(company)
                if line.kind == "info" or not line.amount:
                    continue
                debit_account = component.debit_account_id
                credit_account = component.credit_account_id
                if line.kind in ("earning", "company") and not debit_account:
                    raise UserError(self.env._("Set the debit account of the component %s.", component.name))
                if line.kind in ("deduction", "company") and not credit_account:
                    raise UserError(self.env._("Set the credit account of the component %s.", component.name))
                if line.kind in ("earning", "company"):
                    dist = analytic and debit_account.account_type.startswith("expense") and analytic.id or False
                    grouped[(debit_account.id, False, dist, component.name)] += line.amount
                if line.kind in ("deduction", "company"):
                    grouped[(credit_account.id, component.partner_id.id, False, component.name)] -= line.amount
            if slip.net:
                partner = slip.employee_id.sudo().work_contact_id
                payable.append(
                    (
                        slip,
                        {
                            "account_id": payable_account.id,
                            "partner_id": partner.id,
                            "name": self.env._("Net pay %s", slip.name),
                            "debit": max(-slip.net, 0.0),
                            "credit": max(slip.net, 0.0),
                        },
                    )
                )
        lines = []
        for (account_id, partner_id, analytic_id, label), balance in grouped.items():
            if self.currency_id.is_zero(balance):
                continue
            lines.append(
                {
                    "account_id": account_id,
                    "partner_id": partner_id,
                    "name": label,
                    "debit": max(balance, 0.0),
                    "credit": max(-balance, 0.0),
                    "analytic_distribution": analytic_id and {str(analytic_id): 100} or False,
                }
            )
        return lines, payable

    def _athera_create_move(self, slips):
        self.ensure_one()
        lines, payable = self._athera_move_lines(slips)
        move = self.env["account.move"].create(
            {
                "move_type": "entry",
                "journal_id": self.company_id._athera_payroll_journal().id,
                "date": self.date_to,
                "ref": self.name,
                "company_id": self.company_id.id,
                "athera_payroll_run_id": self.id,
                "line_ids": [fields.Command.create(vals) for vals in lines]
                + [fields.Command.create(vals) for _slip, vals in payable],
            }
        )
        move.action_post()
        payable_lines = move.line_ids.filtered(lambda line: line.account_id == self._athera_payable_account())
        for slip, vals in payable:
            slip.payable_line_id = payable_lines.filtered(
                lambda line, vals=vals: line.partner_id.id == vals["partner_id"] and line.name == vals["name"]
            )[:1]
        return move

    def _athera_reverse_slip(self, slip):
        """Post an entry reversing one payslip's share of the run entry."""
        lines, payable = self._athera_move_lines(slip)
        reverse = []
        for vals in lines + [vals for _slip, vals in payable]:
            reverse.append(fields.Command.create({**vals, "debit": vals["credit"], "credit": vals["debit"]}))
        move = self.env["account.move"].create(
            {
                "move_type": "entry",
                "journal_id": self.company_id._athera_payroll_journal().id,
                "date": fields.Date.context_today(self),
                "ref": self.env._("Cancellation of %s", slip.name),
                "company_id": self.company_id.id,
                "athera_payroll_run_id": self.id,
                "line_ids": reverse,
            }
        )
        move.action_post()
        account = self._athera_payable_account()
        to_match = slip.payable_line_id | move.line_ids.filtered(lambda line: line.account_id == account)
        if len(to_match) > 1:
            to_match.reconcile()
        slip.payable_line_id = False

    # --------------------------------------------------------------- payment
    def action_register_payment(self):
        self._athera_check_manager()
        self.ensure_one()
        lines = self.slip_ids.filtered(lambda s: s.stage == "confirmed").payable_line_id.filtered(
            lambda line: not line.reconciled
        )
        if not lines:
            raise UserError(self.env._("Nothing left to pay in this run."))
        return lines.action_register_payment()

    def action_transfer_file(self):
        """CSV for the bank: employee, bank, account number, holder, amount."""
        self._athera_check_manager()
        self.ensure_one()
        buffer = io.StringIO()
        writer = csv.writer(buffer, delimiter=";")
        writer.writerow(["Nama", "Bank", "No. Rekening", "Atas Nama", "Jumlah", "Keterangan"])
        for slip in self.slip_ids.filtered(lambda s: s.stage == "confirmed" and s.net > 0):
            bank = slip.employee_id.sudo().primary_bank_account_id
            writer.writerow(
                [
                    slip.employee_id.name,
                    bank.bank_name or "",
                    bank.account_number or "",
                    bank.holder_name or slip.employee_id.name,
                    f"{slip.net:.0f}",
                    self.name,
                ]
            )
        attachment = self.env["ir.attachment"].create(
            {
                "name": f"transfer-{self.date_from.strftime('%Y-%m')}-{self.id}.csv",
                "raw": buffer.getvalue().encode("utf-8-sig"),
                "res_model": self._name,
                "res_id": self.id,
            }
        )
        return {"type": "ir.actions.act_url", "url": f"/web/content/{attachment.id}?download=true", "target": "self"}

    def action_send_payslips(self):
        template = self.env.ref("athera_payroll.mail_template_payslip")
        for slip in self.slip_ids.filtered(lambda s: s.stage == "confirmed"):
            template.send_mail(slip.id, email_layout_xmlid="mail.mail_notification_light")
        return True

    # ------------------------------------------------------------ smart buttons
    def action_open_payslips(self):
        action = self.env["ir.actions.act_window"]._for_xml_id("athera_payroll.action_payslips")
        action["domain"] = [("run_id", "=", self.id)]
        action["context"] = {"default_run_id": self.id}
        return action

    def action_open_moves(self):
        return {
            "type": "ir.actions.act_window",
            "res_model": "account.move",
            "name": self.env._("Journal Entries"),
            "view_mode": "list,form",
            "domain": [("athera_payroll_run_id", "=", self.id)],
        }

    def action_open_payments(self):
        return {
            "type": "ir.actions.act_window",
            "res_model": "account.payment",
            "name": self.env._("Payments"),
            "view_mode": "list,form",
            "domain": [("id", "in", self._athera_payments().ids)],
        }

    def unlink(self):
        if any(rec.stage == "confirmed" for rec in self):
            raise UserError(self.env._("Confirmed runs cannot be deleted; cancel them."))
        return super().unlink()
