import ast
from datetime import timedelta

from odoo import api, fields, models

RATING_DAYS = 30


class AtheraHelpdeskTeam(models.Model):
    _name = "athera.helpdesk.team"
    _description = "Helpdesk Team"
    _inherit = ["mail.alias.mixin.optional"]
    _order = "sequence, name"

    name = fields.Char(required=True, translate=True)
    description = fields.Html(translate=True, help="Shown on the customer portal form.")
    sequence = fields.Integer(default=10)
    color = fields.Integer()
    active = fields.Boolean(default=True)
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company, index=True)
    leader_id = fields.Many2one(
        "res.users",
        string="Team Leader",
        domain="[('share', '=', False)]",
        help="Gets the SLA alert when a ticket without assignee misses its deadline.",
    )
    member_ids = fields.Many2many(
        "res.users",
        "athera_helpdesk_team_member_rel",
        "team_id",
        "user_id",
        string="Members",
        domain="[('share', '=', False)]",
        help="Empty: every Helpdesk user.",
    )
    visibility = fields.Selection(
        [("members", "Team members"), ("internal", "All internal users")],
        default="internal",
        required=True,
        help="Team members: only members (and Helpdesk managers) see the team's tickets.",
    )
    stage_ids = fields.Many2many(
        "athera.helpdesk.stage",
        "athera_helpdesk_stage_team_rel",
        "team_id",
        "stage_id",
        string="Stages",
        default=lambda self: self._default_stages(),
    )
    calendar_id = fields.Many2one(
        "resource.calendar",
        string="Working Hours",
        default=lambda self: self.env.company.resource_calendar_id,
        help="SLA deadlines count these working hours and the calendar's public holidays.",
    )
    assign_method = fields.Selection(
        [("manual", "Manual"), ("balanced", "Equal open tickets")],
        string="Assignment",
        default="manual",
        required=True,
        help="Equal open tickets: a new ticket goes to the member with the fewest open tickets in this team.",
    )
    use_sla = fields.Boolean(string="Use SLA Policies", default=True)
    use_rating = fields.Boolean(string="Customer Ratings")
    use_portal = fields.Boolean(string="Open on Portal", default=True, help="Customers can create tickets here.")
    portal_close = fields.Boolean(string="Customers May Close", help="Customers can close their tickets.")
    auto_close = fields.Boolean(string="Automatic Closing")
    auto_close_days = fields.Integer(string="Close After (Days)", default=7)
    auto_close_stage_ids = fields.Many2many(
        "athera.helpdesk.stage",
        "athera_helpdesk_team_autoclose_stage_rel",
        "team_id",
        "stage_id",
        string="Close From Stages",
        help="Only tickets in these stages are closed automatically. Empty: every open stage.",
    )

    ticket_ids = fields.One2many("athera.helpdesk.ticket", "team_id")
    sla_ids = fields.One2many("athera.helpdesk.sla", "team_id", string="SLA Policies")
    open_count = fields.Integer(string="Open", compute="_compute_counts")
    unassigned_count = fields.Integer(string="Unassigned", compute="_compute_counts")
    urgent_count = fields.Integer(string="Urgent", compute="_compute_counts")
    sla_failed_count = fields.Integer(string="SLA Failed", compute="_compute_counts")
    my_count = fields.Integer(string="My Tickets", compute="_compute_counts")
    sla_count = fields.Integer(string="SLA Policies Count", compute="_compute_counts")
    rating_avg = fields.Float(string="Average Rating", compute="_compute_counts", help=f"Last {RATING_DAYS} days, 1–5.")

    def _default_stages(self):
        return self.env["athera.helpdesk.stage"].search([("is_default", "=", True)])

    def _ticket_domain(self, extra=None):
        return [("team_id", "in", self.ids), ("is_closed", "=", False), *(extra or [])]

    @api.depends_context("uid")
    def _compute_counts(self):
        Ticket = self.env["athera.helpdesk.ticket"]
        since = fields.Datetime.now() - timedelta(days=RATING_DAYS)
        for team in self:
            team.open_count = Ticket.search_count(team._ticket_domain())
            team.unassigned_count = Ticket.search_count(team._ticket_domain([("user_id", "=", False)]))
            team.urgent_count = Ticket.search_count(team._ticket_domain([("priority", "=", "3")]))
            team.sla_failed_count = Ticket.search_count(team._ticket_domain([("sla_failed", "=", True)]))
            team.my_count = Ticket.search_count(team._ticket_domain([("user_id", "=", self.env.uid)]))
            team.sla_count = len(team.sla_ids)
            ratings = (
                self.env["rating.rating"]
                .sudo()
                .search(
                    [
                        ("res_model", "=", "athera.helpdesk.ticket"),
                        (
                            "res_id",
                            "in",
                            Ticket.with_context(active_test=False).search([("team_id", "=", team.id)]).ids,
                        ),
                        ("consumed", "=", True),
                        ("rating", ">", 0),
                        ("write_date", ">=", since),
                    ]
                )
            )
            team.rating_avg = sum(ratings.mapped("rating")) / len(ratings) if ratings else 0.0

    # --- e-mail alias -----------------------------------------------------------------------------------------------

    def _alias_get_creation_values(self):
        values = super()._alias_get_creation_values()
        values["alias_model_id"] = self.env["ir.model"]._get("athera.helpdesk.ticket").id
        if self.id:
            defaults = ast.literal_eval(self.alias_defaults or "{}")
            defaults["team_id"] = self.id
            values["alias_defaults"] = str(defaults)
        return values

    # --- helpers ------------------------------------------------------------------------------------------------------

    def _stages(self):
        self.ensure_one()
        return self.stage_ids.sorted(lambda s: (s.sequence, s.id))

    def _first_open_stage(self):
        return self._stages().filtered(lambda s: not s.fold)[:1]

    def _first_closed_stage(self):
        return self._stages().filtered("fold")[:1]

    def _members(self):
        self.ensure_one()
        return self.member_ids or self.env.ref("athera_helpdesk.group_user").all_user_ids.filtered(
            lambda u: not u.share and self.company_id in u.company_ids
        )

    def _balanced_user(self):
        """The member with the fewest open tickets in this team (lowest id on a tie)."""
        self.ensure_one()
        members = self._members().filtered("active")
        if not members:
            return members
        groups = dict(
            self.env["athera.helpdesk.ticket"]
            .sudo()
            ._read_group(self._ticket_domain([("user_id", "in", members.ids)]), ["user_id"], ["__count"])
        )
        return min(members, key=lambda u: (groups.get(u, 0), u.id))

    # --- actions ------------------------------------------------------------------------------------------------------

    def _window(self, name, extra=None, context=None):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": name,
            "res_model": "athera.helpdesk.ticket",
            "view_mode": "kanban,list,form,calendar,pivot,graph,activity",
            "domain": [("team_id", "=", self.id), *(extra or [])],
            "context": {"default_team_id": self.id, **(context or {})},
        }

    def action_open_tickets(self):
        return self._window(self.name, context={"search_default_open": 1})

    def action_open_unassigned(self):
        return self._window(self.env._("Unassigned"), [("user_id", "=", False), ("is_closed", "=", False)])

    def action_open_urgent(self):
        return self._window(self.env._("Urgent"), [("priority", "=", "3"), ("is_closed", "=", False)])

    def action_open_sla_failed(self):
        return self._window(self.env._("SLA Failed"), [("sla_failed", "=", True), ("is_closed", "=", False)])

    def action_open_my(self):
        return self._window(self.env._("My Tickets"), [("user_id", "=", self.env.uid), ("is_closed", "=", False)])

    def action_open_sla(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("SLA Policies"),
            "res_model": "athera.helpdesk.sla",
            "view_mode": "list,form",
            "domain": [("team_id", "=", self.id)],
            "context": {"default_team_id": self.id},
        }

    # --- crons --------------------------------------------------------------------------------------------------------

    @api.model
    def _cron_auto_close(self):
        now = fields.Datetime.now()
        for team in self.sudo().search([("auto_close", "=", True), ("auto_close_days", ">", 0)]):
            stage = team._first_closed_stage()
            if not stage:
                continue
            domain = team._ticket_domain([("date_last_activity", "<", now - timedelta(days=team.auto_close_days))])
            if team.auto_close_stage_ids:
                domain.append(("stage_id", "in", team.auto_close_stage_ids.ids))
            tickets = self.env["athera.helpdesk.ticket"].sudo().search(domain)
            for ticket in tickets:
                ticket.stage_id = stage
                ticket.message_post(
                    body=self.env._(
                        "Closed automatically after %(days)s days without activity.", days=team.auto_close_days
                    ),
                    subtype_xmlid="mail.mt_note",
                )
