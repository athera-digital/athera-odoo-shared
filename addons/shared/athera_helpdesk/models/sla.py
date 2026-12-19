from datetime import UTC, timedelta
from zoneinfo import ZoneInfo

from odoo import api, fields, models
from odoo.exceptions import ValidationError

PRIORITIES = [("0", "Low"), ("1", "Medium"), ("2", "High"), ("3", "Urgent")]
SLA_STATUS = [("ongoing", "Ongoing"), ("reached", "Reached"), ("failed", "Failed")]


def _aware(dt, company):
    """Naive UTC datetime -> aware datetime in the company's timezone (working hours are read in that zone)."""
    return dt.replace(tzinfo=UTC).astimezone(ZoneInfo(company.tz or "UTC"))


def _naive(dt):
    return dt.astimezone(UTC).replace(tzinfo=None)


def plan_hours(calendar, hours, start, company):
    """Datetime (naive UTC) reached after `hours` working hours from `start` (naive UTC), holidays deducted."""
    if not calendar:
        return start + timedelta(hours=hours)
    if hours <= 0:
        return start
    result = calendar.with_company(company).plan_hours(hours, _aware(start, company), compute_leaves=True)
    return _naive(result) if result else False


def work_hours(calendar, start, end, company):
    """Working hours between two naive UTC datetimes (0 when end <= start)."""
    if not start or not end or end <= start:
        return 0.0
    if not calendar:
        return (end - start).total_seconds() / 3600
    return calendar.with_company(company).get_work_hours_count(
        _aware(start, company), _aware(end, company), compute_leaves=True
    )


class AtheraHelpdeskSla(models.Model):
    """SLA policy: which tickets it applies to, what must happen and within how many working hours."""

    _name = "athera.helpdesk.sla"
    _description = "Helpdesk SLA Policy"
    _order = "team_id, sequence, id"

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    description = fields.Text(translate=True)
    team_id = fields.Many2one("athera.helpdesk.team", required=True, ondelete="cascade", index=True)
    company_id = fields.Many2one(related="team_id.company_id", store=True)
    priority = fields.Selection(
        PRIORITIES,
        string="Minimum Priority",
        default="0",
        required=True,
        help="Applies to tickets with this priority or higher.",
    )
    tag_ids = fields.Many2many("athera.helpdesk.tag", string="Tags", help="Any of these tags. Empty: every ticket.")
    partner_ids = fields.Many2many(
        "res.partner", string="Customers", help="These contacts or companies (and their contacts). Empty: everyone."
    )
    partner_category_ids = fields.Many2many(
        "res.partner.category",
        string="Customer Tags",
        help="The customer or its company has one of these tags, e.g. a segment. Empty: every customer.",
    )
    target = fields.Selection(
        [("first_response", "First response"), ("stage", "Reach stage")],
        default="first_response",
        required=True,
        help="First response: an internal user sends the customer a message (not a note).",
    )
    stage_id = fields.Many2one(
        "athera.helpdesk.stage",
        string="Target Stage",
        help="Reached when the ticket gets to this stage or a later one.",
    )
    time = fields.Float(string="Within (Working Hours)", required=True, default=8.0)
    calendar_id = fields.Many2one(
        "resource.calendar",
        string="Working Hours",
        help="Empty: the team's working hours. Use a 24-hour calendar for round-the-clock policies.",
    )
    exclude_stage_ids = fields.Many2many(
        "athera.helpdesk.stage",
        "athera_helpdesk_sla_exclude_stage_rel",
        "sla_id",
        "stage_id",
        string="Excluded Stages",
        help="Time spent in these stages does not count, e.g. waiting for the customer.",
    )

    _time_positive = models.Constraint("CHECK(time > 0)", "The SLA time must be positive.")

    @api.constrains("target", "stage_id")
    def _check_stage(self):
        for sla in self.filtered(lambda s: s.target == "stage" and not s.stage_id):
            raise ValidationError(self.env._("SLA %(name)s needs a target stage.", name=sla.name))

    def _calendar(self):
        self.ensure_one()
        return self.calendar_id or self.team_id.calendar_id

    def _matches(self, ticket):
        self.ensure_one()
        if ticket.team_id != self.team_id or int(ticket.priority or 0) < int(self.priority):
            return False
        if self.tag_ids and not (self.tag_ids & ticket.tag_ids):
            return False
        customer = ticket.partner_id
        if self.partner_ids:
            if not customer or not (customer | customer.commercial_partner_id) & self.partner_ids:
                return False
        if self.partner_category_ids:
            tags = customer.category_id | customer.commercial_partner_id.category_id
            if not customer or not (tags & self.partner_category_ids):
                return False
        return True

    def _is_reached(self, ticket):
        self.ensure_one()
        if self.target == "first_response":
            return bool(ticket.date_first_response)
        return ticket.stage_id.sequence >= self.stage_id.sequence and ticket.stage_id in ticket.team_id.stage_ids


class AtheraHelpdeskSlaStatus(models.Model):
    """One SLA policy on one ticket: its deadline and whether it was met."""

    _name = "athera.helpdesk.sla.status"
    _description = "Helpdesk SLA Status"
    _order = "deadline, id"
    _rec_name = "sla_id"

    ticket_id = fields.Many2one("athera.helpdesk.ticket", required=True, ondelete="cascade", index=True)
    sla_id = fields.Many2one("athera.helpdesk.sla", string="SLA Policy", required=True, ondelete="cascade", index=True)
    team_id = fields.Many2one(related="ticket_id.team_id", store=True)
    user_id = fields.Many2one(related="ticket_id.user_id", store=True, string="Assignee")
    company_id = fields.Many2one(related="ticket_id.company_id", store=True)
    target = fields.Selection(related="sla_id.target", store=True)
    deadline = fields.Datetime(readonly=True)
    date_paused = fields.Datetime(string="Paused Since", readonly=True, help="Ticket is in an excluded stage.")
    date_reached = fields.Datetime(string="Reached On", readonly=True)
    status = fields.Selection(SLA_STATUS, default="ongoing", required=True, readonly=True, index=True)
    hours_to_reach = fields.Float(
        string="Working Hours to Reach", readonly=True, aggregator="avg", help="From ticket creation."
    )
    color = fields.Integer(compute="_compute_color")

    _ticket_sla_unique = models.Constraint("UNIQUE(ticket_id, sla_id)", "A policy applies once per ticket.")

    @api.depends("status")
    def _compute_color(self):
        for line in self:
            line.color = {"reached": 10, "failed": 1}.get(line.status, 0)

    def _start(self):
        """Deadline from the ticket's creation."""
        for line in self:
            calendar = line.sla_id._calendar()
            line.deadline = plan_hours(
                calendar, line.sla_id.time, line.ticket_id.create_date or fields.Datetime.now(), line.company_id
            )

    def _pause(self, when):
        self.filtered(lambda line: line.status == "ongoing" and not line.date_paused).date_paused = when

    def _resume(self, when):
        """Move the deadline by the working hours that were left when the ticket was paused."""
        for line in self.filtered("date_paused"):
            calendar = line.sla_id._calendar()
            left = work_hours(calendar, line.date_paused, line.deadline, line.company_id) if line.deadline else 0.0
            if line.status == "ongoing" and line.deadline and line.deadline > line.date_paused:
                line.deadline = plan_hours(calendar, left, when, line.company_id)
            line.date_paused = False

    def _reach(self, when):
        for line in self.filtered(lambda s: not s.date_reached):
            line._resume(when)
            calendar = line.sla_id._calendar()
            on_time = line.status != "failed" and (not line.deadline or when <= line.deadline)
            line.write(
                {
                    "date_reached": when,
                    "status": "reached" if on_time else "failed",
                    "hours_to_reach": work_hours(calendar, line.ticket_id.create_date, when, line.company_id),
                }
            )

    @api.model
    def _cron_check_deadlines(self):
        now = fields.Datetime.now()
        late = self.sudo().search([("status", "=", "ongoing"), ("date_paused", "=", False), ("deadline", "<", now)])
        late.status = "failed"
        for line in late:
            ticket = line.ticket_id
            user = ticket.user_id or ticket.team_id.leader_id
            if user:
                ticket.activity_schedule(
                    "mail.mail_activity_data_todo",
                    user_id=user.id,
                    summary=self.env._("SLA missed: %(policy)s", policy=line.sla_id.name),
                )
