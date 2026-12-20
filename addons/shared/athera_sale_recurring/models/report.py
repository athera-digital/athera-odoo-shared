from odoo import fields, models, tools


class AtheraRecurringMonth(models.Model):
    """MRR movement per company and month, from the log: opening, new, expansion, contraction, churn, closing."""

    _name = "athera.recurring.month"
    _description = "Monthly MRR"
    _auto = False
    _order = "month desc, company_id"

    company_id = fields.Many2one("res.company", readonly=True)
    currency_id = fields.Many2one("res.currency", readonly=True)
    month = fields.Date(readonly=True)
    opening_mrr = fields.Monetary(string="Opening MRR", readonly=True, aggregator=False)
    new_mrr = fields.Monetary(string="New MRR", readonly=True)
    expansion_mrr = fields.Monetary(string="Expansion MRR", readonly=True)
    contraction_mrr = fields.Monetary(string="Contraction MRR", readonly=True)
    churn_mrr = fields.Monetary(string="Churned MRR", readonly=True)
    renewal_mrr = fields.Monetary(string="Renewal Change", readonly=True)
    net_mrr = fields.Monetary(string="Net MRR Change", readonly=True)
    closing_mrr = fields.Monetary(string="Closing MRR", readonly=True, aggregator=False)
    churn_rate = fields.Float(string="Churn Rate (%)", readonly=True, aggregator="avg")

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(f"""
            CREATE VIEW {self._table} AS (
            WITH bounds AS (
                SELECT company_id, date_trunc('month', MIN(date))::date AS first_month
                  FROM athera_recurring_log GROUP BY company_id
            ), months AS (
                SELECT b.company_id,
                       generate_series(b.first_month, date_trunc('month', CURRENT_DATE)::date,
                                       interval '1 month')::date AS month
                  FROM bounds b
            ), moves AS (
                SELECT m.company_id, m.month,
                       COALESCE(SUM(l.mrr_change) FILTER (WHERE l.event = 'new'), 0) AS new_mrr,
                       COALESCE(SUM(l.mrr_change) FILTER (WHERE l.event = 'expansion'), 0) AS expansion_mrr,
                       COALESCE(SUM(l.mrr_change) FILTER (WHERE l.event = 'contraction'), 0) AS contraction_mrr,
                       COALESCE(SUM(l.mrr_change) FILTER (WHERE l.event = 'churn'), 0) AS churn_mrr,
                       COALESCE(SUM(l.mrr_change) FILTER (WHERE l.event = 'renewal'), 0) AS renewal_mrr,
                       COALESCE(SUM(l.mrr_change), 0) AS net_mrr
                  FROM months m
             LEFT JOIN athera_recurring_log l
                    ON l.company_id = m.company_id AND date_trunc('month', l.date)::date = m.month
              GROUP BY m.company_id, m.month
            ), running AS (
                SELECT mv.*,
                       SUM(mv.net_mrr) OVER (PARTITION BY mv.company_id ORDER BY mv.month) AS closing_mrr
                  FROM moves mv
            )
            SELECT row_number() OVER (ORDER BY r.company_id, r.month) AS id,
                   r.company_id, c.currency_id, r.month,
                   r.closing_mrr - r.net_mrr AS opening_mrr,
                   r.new_mrr, r.expansion_mrr, r.contraction_mrr, r.churn_mrr, r.renewal_mrr, r.net_mrr,
                   r.closing_mrr,
                   CASE WHEN r.closing_mrr - r.net_mrr > 0
                        THEN 100.0 * -r.churn_mrr / (r.closing_mrr - r.net_mrr) ELSE 0 END AS churn_rate
              FROM running r JOIN res_company c ON c.id = r.company_id
            )
        """)


class AtheraRecurringCohort(models.Model):
    """One row per subscription and month since its start while it was active (retention by start month)."""

    _name = "athera.recurring.cohort"
    _description = "Subscription Retention"
    _auto = False
    _order = "cohort_month desc, month_number"

    order_id = fields.Many2one("sale.order", string="Subscription", readonly=True)
    company_id = fields.Many2one("res.company", readonly=True)
    plan_id = fields.Many2one("athera.recurring.plan", string="Plan", readonly=True)
    cohort_month = fields.Date(string="Start Month", readonly=True)
    month_number = fields.Integer(string="Months Since Start", readonly=True, aggregator=False)
    active_count = fields.Integer(string="Active", readonly=True)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(f"""
            CREATE VIEW {self._table} AS (
            SELECT row_number() OVER (ORDER BY so.id, g.month) AS id,
                   so.id AS order_id, so.company_id, so.athera_plan_id AS plan_id,
                   date_trunc('month', so.athera_start_date)::date AS cohort_month,
                   ((EXTRACT(YEAR FROM age(g.month, date_trunc('month', so.athera_start_date))) * 12)
                     + EXTRACT(MONTH FROM age(g.month, date_trunc('month', so.athera_start_date))))::int
                     AS month_number,
                   1 AS active_count
              FROM sale_order so
             CROSS JOIN LATERAL generate_series(
                   date_trunc('month', so.athera_start_date),
                   date_trunc('month', CASE WHEN so.athera_state = 'closed'
                                            THEN COALESCE(so.athera_close_date, CURRENT_DATE)
                                            ELSE CURRENT_DATE END),
                   interval '1 month') AS g(month)
             WHERE so.athera_is_subscription AND so.state = 'sale' AND so.athera_start_date IS NOT NULL
               AND so.athera_start_date <= CURRENT_DATE
            )
        """)
