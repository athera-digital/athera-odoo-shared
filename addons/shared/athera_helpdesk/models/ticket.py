from odoo import api, fields, models
from odoo.exceptions import UserError

from .sla import PRIORITIES, work_hours

SLA_FIELDS = {"team_id", "priority", "tag_ids", "partner_id"}


class AtheraHelpdeskTicket(models.Model):
    _name = "athera.helpdesk.ticket"
    _description = "Helpdesk Ticket"
    _inherit = ["portal.mixin", "mail.activity.mixin", "rating.mixin"]
    _order = "priority desc, sla_deadline, id desc"
    _primary_email = "email_from"
    _mail_thread_customer = True
    _mail_post_access = "read"
    _check_company_auto = True

    name = fields.Char(string="Subject", required=True, tracking=True)
    number = fields.Char(string="Reference", default="/", readonly=True, copy=False, index=True)
    description = fields.Html()
    active = fields.Boolean(default=True)
    team_id = fields.Many2one(
        "athera.helpdesk.team",
        required=True,
        index=True,
        tracking=True,
        check_company=True,
        default=lambda self: self.env["athera.helpdesk.team"].search(
            [("company_id", "in", self.env.companies.ids)], limit=1
        ),
    )
    company_id = fields.Many2one(related="team_id.company_id", store=True, index=True)
    stage_id = fields.Many2one(
        "athera.helpdesk.stage",
        tracking=True,
        index=True,
        copy=False,
        group_expand="_read_group_stage_ids",
        domain="[('team_ids', 'in', team_id)]",
        compute="_compute_stage_id",
        store=True,
        readonly=False,
    )
    is_closed = fields.Boolean(related="stage_id.fold", store=True, string="Closed", index=True)
    user_id = fields.Many2one(
        "res.users", string="Assigned To", tracking=True, index=True, domain="[('share', '=', False)]"
    )
    partner_id = fields.Many2one("res.partner", string="Customer", tracking=True, index=True)
    commercial_partner_id = fields.Many2one(related="partner_id.commercial_partner_id", store=True, index=True)
    email_from = fields.Char(string="Customer E-mail", compute="_compute_partner_contact", store=True, readonly=False)
    partner_phone = fields.Char(string="Customer Phone", compute="_compute_partner_contact", store=True, readonly=False)
    priority = fields.Selection(PRIORITIES, default="0", required=True, tracking=True, index=True)
    tag_ids = fields.Many2many("athera.helpdesk.tag", string="Tags")
    color = fields.Integer()
    kanban_state = fields.Selection(
        [("normal", "In progress"), ("blocked", "Blocked"), ("done", "Ready")],
        default="normal",
        required=True,
        copy=False,
    )

    date_assign = fields.Datetime(string="Assigned On", readonly=True, copy=False)
    date_first_response = fields.Datetime(string="First Response", readonly=True, copy=False)
    date_closed = fields.Datetime(string="Closed On", readonly=True, copy=False, index=True)
    date_last_stage_update = fields.Datetime(string="Last Stage Update", readonly=True, copy=False)
    date_last_activity = fields.Datetime(
        string="Last Activity", readonly=True, copy=False, help="Last message or stage change (automatic closing)."
    )
    hours_first_response = fields.Float(
        string="Working Hours to First Response", readonly=True, copy=False, aggregator="avg"
    )
    hours_close = fields.Float(string="Working Hours to Close", readonly=True, copy=False, aggregator="avg")

    sla_status_ids = fields.One2many("athera.helpdesk.sla.status", "ticket_id", string="SLA")
    sla_deadline = fields.Datetime(
        string="SLA Deadline", compute="_compute_sla", store=True, index=True, help="Earliest open SLA deadline."
    )
    sla_failed = fields.Boolean(string="SLA Failed", compute="_compute_sla", store=True, index=True)
    sla_reached = fields.Boolean(string="SLA Met", compute="_compute_sla", store=True)
    sla_count = fields.Integer(compute="_compute_sla_count")
    partner_ticket_count = fields.Integer(string="Customer's Tickets", compute="_compute_partner_ticket_count")
    portal_close = fields.Boolean(related="team_id.portal_close")

    # --- computes -----------------------------------------------------------------------------------------------------

    @api.depends("team_id")
    def _compute_stage_id(self):
        for ticket in self:
            if not ticket.team_id:
                ticket.stage_id = False
            elif not ticket.stage_id or ticket.stage_id not in ticket.team_id.stage_ids:
                ticket.stage_id = ticket.team_id._first_open_stage()

    @api.depends("partner_id")
    def _compute_partner_contact(self):
        for ticket in self.filtered("partner_id"):
            ticket.email_from = ticket.partner_id.email or ticket.email_from
            ticket.partner_phone = ticket.partner_id.phone or ticket.partner_phone

    @api.depends("sla_status_ids.status", "sla_status_ids.deadline", "sla_status_ids.date_paused")
    def _compute_sla(self):
        for ticket in self:
            lines = ticket.sla_status_ids
            ongoing = lines.filtered(lambda s: s.status == "ongoing" and s.deadline and not s.date_paused)
            ticket.sla_deadline = min(ongoing.mapped("deadline")) if ongoing else False
            ticket.sla_failed = any(s.status == "failed" for s in lines)
            ticket.sla_reached = bool(lines) and all(s.status == "reached" for s in lines)

    def _compute_sla_count(self):
        for ticket in self:
            ticket.sla_count = len(ticket.sla_status_ids)

    def _compute_partner_ticket_count(self):
        for ticket in self:
            partner = ticket.commercial_partner_id
            ticket.partner_ticket_count = (
                self.search_count([("commercial_partner_id", "=", partner.id)]) if partner else 0
            )

    def _compute_access_url(self):
        super()._compute_access_url()
        for ticket in self:
            ticket.access_url = f"/my/tickets/{ticket.id}"

    @api.model
    def _read_group_stage_ids(self, stages, domain):
        team_id = self.env.context.get("default_team_id")
        if team_id:
            return stages.search([("team_ids", "in", team_id)], order=stages._order)
        return stages

    # --- create / write -----------------------------------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        now = fields.Datetime.now()
        for vals in vals_list:
            vals.setdefault("date_last_activity", now)
            vals.setdefault("date_last_stage_update", now)
            if vals.get("user_id"):
                vals["date_assign"] = now
            if vals.get("partner_id") and not vals.get("email_from"):
                vals["email_from"] = self.env["res.partner"].browse(vals["partner_id"]).email
        tickets = super().create(vals_list)
        for ticket in tickets:
            ticket.number = ticket._next_number()
            if not ticket.user_id and ticket.team_id.assign_method == "balanced":
                user = ticket.team_id._balanced_user()
                if user:
                    ticket.write({"user_id": user.id})
            if ticket.partner_id:
                ticket.message_subscribe(ticket.partner_id.ids)
        tickets.sudo()._sla_apply()
        return tickets

    def write(self, vals):
        now = fields.Datetime.now()
        if vals.get("user_id"):
            vals["date_assign"] = now
        old_stages = {ticket: ticket.stage_id for ticket in self} if "stage_id" in vals else {}
        if "stage_id" in vals:
            vals.setdefault("date_last_stage_update", now)
            vals.setdefault("date_last_activity", now)
            if vals["stage_id"] and self.env["athera.helpdesk.stage"].browse(vals["stage_id"]).fold:
                vals.setdefault("date_closed", now)
            else:
                vals["date_closed"] = False
        res = super().write(vals)
        if SLA_FIELDS & set(vals):
            self.sudo()._sla_apply()
        if old_stages:
            for ticket in self:
                if ticket.stage_id != old_stages[ticket]:
                    ticket._on_stage_change(old_stages[ticket], now)
        return res

    def _next_number(self):
        self.ensure_one()
        Sequence = self.env["ir.sequence"].sudo()
        sequence = Sequence.search(
            [("code", "=", "athera.helpdesk.ticket"), ("company_id", "=", self.company_id.id)], limit=1
        )
        if not sequence:
            sequence = Sequence.create(
                {
                    "name": f"Helpdesk Ticket {self.company_id.name}",
                    "code": "athera.helpdesk.ticket",
                    "prefix": "HD/%(year)s/",
                    "padding": 5,
                    "company_id": self.company_id.id,
                }
            )
        return sequence.next_by_id()

    def _on_stage_change(self, old_stage, now):
        self.ensure_one()
        stage = self.stage_id
        lines = self.sudo().sla_status_ids
        for line in lines:
            excluded = line.sla_id.exclude_stage_ids
            if stage in excluded and old_stage not in excluded:
                line._pause(now)
            elif old_stage in excluded and stage not in excluded:
                line._resume(now)
        lines.filtered(lambda s: s.target == "stage" and s.sla_id._is_reached(self))._reach(now)
        if stage.fold:
            self.sudo().hours_close = work_hours(self.team_id.calendar_id, self.create_date, now, self.company_id)
            if self.team_id.use_rating and stage.rating_template_id and self.partner_id:
                self.rating_send_request(stage.rating_template_id, lang=self.partner_id.lang, force_send=False)
        if stage.template_id and self.partner_id:
            self.message_post_with_source(stage.template_id, subtype_xmlid="mail.mt_comment")

    # --- SLA ---------------------------------------------------------------------------------------------------------

    def _sla_apply(self):
        """Add the lines of policies that now apply; drop open lines of policies that no longer apply."""
        Status = self.env["athera.helpdesk.sla.status"]
        for ticket in self:
            policies = (
                self.env["athera.helpdesk.sla"].search([("team_id", "=", ticket.team_id.id)])
                if ticket.team_id.use_sla
                else self.env["athera.helpdesk.sla"]
            )
            matching = policies.filtered(lambda p, t=ticket: p._matches(t))
            stale = ticket.sla_status_ids.filtered(lambda s, m=matching: s.sla_id not in m and s.status == "ongoing")
            stale.unlink()
            present = ticket.sla_status_ids.sla_id
            new = Status.create([{"ticket_id": ticket.id, "sla_id": policy.id} for policy in matching - present])
            new._start()
            now = fields.Datetime.now()
            if ticket.stage_id in new.sla_id.exclude_stage_ids:
                new.filtered(lambda s, t=ticket: t.stage_id in s.sla_id.exclude_stage_ids)._pause(now)
            new.filtered(lambda s, t=ticket: s.sla_id._is_reached(t))._reach(now)

    # --- mail ---------------------------------------------------------------------------------------------------------

    @api.model
    def message_new(self, msg_dict, custom_values=None):
        values = dict(custom_values or {})
        if not msg_dict.get("author_id") and msg_dict.get("email_from"):
            author = self.env["mail.thread"]._partner_find_from_emails_single([msg_dict["email_from"]], no_create=False)
            msg_dict["author_id"] = author.id
        values.setdefault("name", msg_dict.get("subject") or self.env._("No Subject"))
        values.setdefault("partner_id", msg_dict.get("author_id"))
        values.setdefault("email_from", msg_dict.get("email_from"))
        return super(AtheraHelpdeskTicket, self.with_context(mail_create_nolog=True)).message_new(
            msg_dict, custom_values=values
        )

    def _message_post_after_hook(self, message):
        res = super()._message_post_after_hook(message)
        now = fields.Datetime.now()
        if self:
            self.sudo().write({"date_last_activity": now})
        author = message.author_id
        is_comment = message.message_type in ("comment", "email") and message.subtype_id == self.env.ref(
            "mail.mt_comment"
        )
        internal = author and author.user_ids and not all(author.user_ids.mapped("share"))
        for ticket in self.filtered(lambda t: not t.date_first_response):
            if is_comment and internal and author != ticket.partner_id:
                ticket.sudo().write(
                    {
                        "date_first_response": now,
                        "hours_first_response": work_hours(
                            ticket.team_id.calendar_id, ticket.create_date, now, ticket.company_id
                        ),
                    }
                )
                ticket.sudo().sla_status_ids.filtered(lambda s: s.target == "first_response")._reach(now)
        return res

    def _rating_get_partner(self):
        return self.partner_id or super()._rating_get_partner()

    # --- actions ------------------------------------------------------------------------------------------------------

    def action_assign_to_me(self):
        self.write({"user_id": self.env.uid})
        return True

    def action_close(self):
        for ticket in self:
            stage = ticket.team_id._first_closed_stage()
            if not stage:
                raise UserError(self.env._("Team %(team)s has no closed stage.", team=ticket.team_id.name))
            ticket.stage_id = stage
        return True

    def action_reopen(self):
        now = fields.Datetime.now()
        for ticket in self.filtered("is_closed"):
            ticket.write({"stage_id": ticket.team_id._first_open_stage().id, "hours_close": 0.0})
            reached = ticket.sudo().sla_status_ids.filtered(lambda s: s.target == "stage" and s.status == "reached")
            reached.write({"status": "ongoing", "date_reached": False, "hours_to_reach": 0.0})
            reached.filtered(lambda s: s.deadline and s.deadline < now).status = "failed"
        return True

    def action_portal_close(self):
        """Close from the customer portal (team option)."""
        self.ensure_one()
        if not self.team_id.portal_close:
            raise UserError(self.env._("This team does not let customers close tickets."))
        if not self.is_closed:
            self.sudo().action_close()
            self.sudo().message_post(body=self.env._("Closed by the customer."), author_id=self.env.user.partner_id.id)
        return True

    def action_open_sla(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("SLA"),
            "res_model": "athera.helpdesk.sla.status",
            "view_mode": "list,form",
            "domain": [("ticket_id", "=", self.id)],
            "context": {"create": False},
        }

    def action_open_partner_tickets(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Customer's Tickets"),
            "res_model": self._name,
            "view_mode": "list,kanban,form",
            "domain": [("commercial_partner_id", "=", self.commercial_partner_id.id)],
            "context": {"create": False},
        }
