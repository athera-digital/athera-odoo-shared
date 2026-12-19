from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    athera_deferred_revenue_account_id = fields.Many2one(
        "account.account",
        string="Deferred Revenue Account",
        check_company=True,
        domain="[('account_type', 'in', ('liability_current', 'liability_non_current'))]",
    )
    athera_deferred_expense_account_id = fields.Many2one(
        "account.account",
        string="Deferred Expense Account",
        check_company=True,
        domain="[('account_type', 'in', ('asset_current', 'asset_prepayments', 'asset_non_current'))]",
    )
    athera_deferred_journal_id = fields.Many2one(
        "account.journal",
        string="Deferral Journal",
        check_company=True,
        domain="[('type', '=', 'general')]",
    )
    athera_deferred_method = fields.Selection(
        [("month", "By months"), ("day", "By days")],
        string="Deferral Method",
        default="month",
        required=True,
    )

    def _athera_deferred_fill_defaults(self):
        """Fill empty deferral settings from the company's chart template (no hard-coded account codes)."""
        chart = self.env["account.chart.template"]
        for company in self:
            values = {}
            if company.chart_template and not (
                company.athera_deferred_revenue_account_id and company.athera_deferred_expense_account_id
            ):
                data = chart.with_company(company)._get_chart_template_data(company.chart_template)
                template = data.get("res.company", {}).get(company.id, {})
                for ours, theirs in (
                    ("athera_deferred_revenue_account_id", "deferred_revenue_account_id"),
                    ("athera_deferred_expense_account_id", "deferred_expense_account_id"),
                ):
                    xmlid = template.get(theirs)
                    if xmlid and not company[ours]:
                        account = chart.with_company(company).ref(xmlid, raise_if_not_found=False)
                        if account:
                            values[ours] = account.id
            if not company.athera_deferred_journal_id:
                journal = self.env["account.journal"].search(
                    [("company_id", "=", company.id), ("type", "=", "general")], order="sequence, id", limit=1
                )
                if journal:
                    values["athera_deferred_journal_id"] = journal.id
            if values:
                company.sudo().write(values)
