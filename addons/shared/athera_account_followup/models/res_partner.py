import re
from urllib.parse import quote

from odoo import fields, models
from odoo.exceptions import UserError
from odoo.tools import format_amount


def wa_phone(phone):
    """Digits for wa.me: 08… / +62 8… / 8… → 628…; empty when it cannot be a phone number."""
    digits = re.sub(r"\D", "", phone or "")
    if digits.startswith("0"):
        digits = "62" + digits[1:]
    elif digits.startswith("8"):
        digits = "62" + digits
    return digits if 10 <= len(digits) <= 15 else ""


class ResPartner(models.Model):
    _inherit = "res.partner"

    athera_followup_level_id = fields.Many2one("athera.followup.level", string="Last Follow-up Level", copy=False)
    athera_followup_date = fields.Datetime(string="Last Follow-up", copy=False)
    athera_followup_next_date = fields.Date(string="Next Follow-up Not Before", copy=False)
    athera_followup_blocked = fields.Boolean(string="Exclude from Follow-up", copy=False)
    athera_followup_note = fields.Text(string="Follow-up Note", copy=False)
    athera_followup_log_count = fields.Integer(string="Follow-ups", compute="_compute_athera_followup_log_count")

    def _compute_athera_followup_log_count(self):
        domain = [("partner_id", "in", self.commercial_partner_id.ids)]
        logs = self.env["athera.followup.log"].sudo()
        counts = dict(logs._read_group(domain, groupby=["partner_id"], aggregates=["__count"]))
        for partner in self:
            partner.athera_followup_log_count = counts.get(partner.commercial_partner_id, 0)

    def _athera_followup_domain(self, company=None):
        self.ensure_one()
        company = company or self.env.company
        return [
            ("company_id", "child_of", company.id),
            ("partner_id", "child_of", self.commercial_partner_id.id),
            ("parent_state", "=", "posted"),
            ("account_id.account_type", "=", "asset_receivable"),
            ("reconciled", "=", False),
            ("amount_residual", ">", 0),
            ("no_followup", "=", False),
            ("date_maturity", "<", fields.Date.context_today(self)),
        ]

    def _athera_followup_lines(self, company=None):
        """Overdue receivable items of this customer (used by the reminder e-mail and WhatsApp text)."""
        return (
            self.env["account.move.line"]
            .sudo()
            .search(self._athera_followup_domain(company), order="date_maturity, id")
        )

    def _athera_followup_text(self, level, company=None):
        self.ensure_one()
        company = company or self.env.company
        lines = self._athera_followup_lines(company)
        amount = format_amount(self.env, sum(lines.mapped("amount_residual")), company.currency_id)
        invoices = ", ".join(lines.move_id.mapped("name"))
        return (level.whatsapp_text or "").format(
            partner=self.commercial_partner_id.name, amount=amount, invoices=invoices, company=company.name
        )

    def _athera_followup_whatsapp_url(self, level, company=None):
        self.ensure_one()
        partner = self.commercial_partner_id
        phone = wa_phone(partner.phone)
        if not phone:
            raise UserError(self.env._("Customer %s has no valid phone number.", partner.name))
        return f"https://wa.me/{phone}?text={quote(self._athera_followup_text(level, company), safe='')}"

    def _athera_followup_done(self, level, channel, company):
        """Log one reminder and remember it on the customer."""
        partner = self.commercial_partner_id
        overdue = sum(partner._athera_followup_lines(company).mapped("amount_residual"))
        logs = self.env["athera.followup.log"].sudo()
        channel_label = dict(logs._fields["channel"]._description_selection(self.env))[channel]
        logs.create(
            {
                "partner_id": partner.id,
                "company_id": company.id,
                "level_id": level.id,
                "channel": channel,
                "overdue_amount": overdue,
            }
        )
        partner.sudo().write({"athera_followup_level_id": level.id, "athera_followup_date": fields.Datetime.now()})
        partner.sudo().message_post(
            body=self.env._(
                "Payment follow-up %(level)s sent by %(channel)s (overdue %(amount)s).",
                level=level.name,
                channel=channel_label,
                amount=format_amount(self.env, overdue, company.currency_id),
            ),
            subtype_xmlid="mail.mt_note",
        )

    def action_open_followup_log(self):
        self.ensure_one()
        name = self.env._("Follow-up Log")
        return {
            "type": "ir.actions.act_window",
            "name": name,
            "res_model": "athera.followup.log",
            "view_mode": "list,pivot,graph",
            "domain": [("partner_id", "=", self.commercial_partner_id.id)],
        }
