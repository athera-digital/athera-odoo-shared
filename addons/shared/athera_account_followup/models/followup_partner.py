from datetime import timedelta

from odoo import fields, models, tools

STATUS = [("action", "To Do"), ("waiting", "Waiting"), ("blocked", "Blocked"), ("done", "Up to Date")]


class AtheraFollowupPartner(models.Model):
    """One row per customer and company with overdue receivable items."""

    _name = "athera.followup.partner"
    _description = "Follow-up Status"
    _auto = False
    _order = "days_overdue desc, partner_id"

    partner_id = fields.Many2one("res.partner", string="Customer", readonly=True)
    company_id = fields.Many2one("res.company", readonly=True)
    currency_id = fields.Many2one("res.currency", readonly=True)
    email = fields.Char(related="partner_id.email")
    phone = fields.Char(related="partner_id.phone")
    overdue_amount = fields.Monetary(readonly=True)
    due_amount = fields.Monetary(string="Total Due", readonly=True)
    oldest_due_date = fields.Date(readonly=True)
    days_overdue = fields.Integer(readonly=True, aggregator="max")
    document_count = fields.Integer(string="Overdue Documents", readonly=True)
    last_level_id = fields.Many2one("athera.followup.level", string="Last Level", readonly=True)
    last_date = fields.Datetime(string="Last Follow-up", readonly=True)
    next_date = fields.Date(string="Not Before", readonly=True)
    next_level_id = fields.Many2one("athera.followup.level", string="Next Level", readonly=True)
    status = fields.Selection(STATUS, readonly=True)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        open_items = """
            FROM account_move_line aml
            JOIN account_account acc ON acc.id = aml.account_id AND acc.account_type = 'asset_receivable'
            JOIN res_partner rp ON rp.id = aml.partner_id
           WHERE aml.parent_state = 'posted' AND NOT aml.reconciled AND aml.amount_residual > 0
             AND NOT COALESCE(aml.no_followup, FALSE)
        """
        self.env.cr.execute(
            f"""
            CREATE VIEW {self._table} AS (
                WITH overdue AS (
                    SELECT rp.commercial_partner_id AS partner_id, aml.company_id,
                           SUM(aml.amount_residual) AS overdue_amount,
                           MIN(COALESCE(aml.date_maturity, aml.date)) AS oldest_due_date,
                           COUNT(DISTINCT aml.move_id) AS document_count
                    {open_items}
                     AND COALESCE(aml.date_maturity, aml.date) < CURRENT_DATE
                    GROUP BY rp.commercial_partner_id, aml.company_id
                ), due AS (
                    SELECT rp.commercial_partner_id AS partner_id, aml.company_id,
                           SUM(aml.amount_residual) AS due_amount
                    {open_items}
                    GROUP BY rp.commercial_partner_id, aml.company_id
                ), base AS (
                    SELECT o.*, d.due_amount, c.currency_id,
                           (CURRENT_DATE - o.oldest_due_date) AS days_overdue,
                           p.athera_followup_date AS last_date,
                           p.athera_followup_next_date AS next_date,
                           COALESCE(p.athera_followup_blocked, FALSE) AS blocked,
                           -- the last level counts only while the last reminder is newer than the oldest overdue item
                           CASE WHEN p.athera_followup_date::date >= o.oldest_due_date
                                THEN p.athera_followup_level_id END AS last_level_id
                      FROM overdue o
                      JOIN due d ON d.partner_id = o.partner_id AND d.company_id = o.company_id
                      JOIN res_company c ON c.id = o.company_id
                      JOIN res_partner p ON p.id = o.partner_id
                ), leveled AS (
                    SELECT b.*,
                           (SELECT l.id
                              FROM athera_followup_level l
                              LEFT JOIN athera_followup_level last ON last.id = b.last_level_id
                             WHERE l.active
                               AND (l.company_id IS NULL OR l.company_id = b.company_id)
                               AND l.delay <= b.days_overdue
                               AND (last.id IS NULL OR (l.sequence, l.id) > (last.sequence, last.id))
                             ORDER BY l.sequence DESC, l.id DESC
                             LIMIT 1) AS next_level_id
                      FROM base b
                )
                SELECT partner_id * 1000 + company_id AS id,
                       partner_id, company_id, currency_id, overdue_amount, due_amount, oldest_due_date,
                       days_overdue, document_count, last_level_id, last_date, next_date, next_level_id,
                       CASE WHEN blocked THEN 'blocked'
                            WHEN next_level_id IS NULL THEN 'done'
                            WHEN next_date > CURRENT_DATE THEN 'waiting'
                            ELSE 'action' END AS status
                  FROM leveled
            )
            """
        )

    def action_send(self):
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Send Follow-up"),
            "res_model": "athera.followup.send",
            "view_mode": "form",
            "target": "new",
            "context": {"active_model": self._name, "active_ids": self.ids},
        }

    def action_whatsapp(self):
        self.ensure_one()
        level = self.next_level_id or self.last_level_id
        if not level:
            level = self.env["athera.followup.level"].search(
                ["|", ("company_id", "=", False), ("company_id", "=", self.company_id.id)], limit=1
            )
        partner = self.partner_id.with_company(self.company_id)
        url = partner._athera_followup_whatsapp_url(level, self.company_id)
        partner._athera_followup_done(level, "whatsapp", self.company_id)
        return {"type": "ir.actions.act_url", "target": "new", "url": url}

    def action_postpone(self):
        next_date = fields.Date.context_today(self) + timedelta(days=7)
        self.partner_id.sudo().write({"athera_followup_next_date": next_date})
        return True

    def action_open_items(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Overdue Items of %s", self.partner_id.display_name),
            "res_model": "account.move.line",
            "view_mode": "list,pivot,graph",
            "domain": self.partner_id._athera_followup_domain(self.company_id),
            "context": {"create": False},
        }
