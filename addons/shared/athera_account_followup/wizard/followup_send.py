from odoo import api, fields, models


class AtheraFollowupSend(models.TransientModel):
    _name = "athera.followup.send"
    _description = "Send Follow-up"

    line_ids = fields.One2many("athera.followup.send.line", "wizard_id")

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        if self.env.context.get("active_model") == "athera.followup.partner":
            rows = self.env["athera.followup.partner"].browse(self.env.context.get("active_ids", []))
            values["line_ids"] = [
                fields.Command.create(
                    {
                        "partner_id": row.partner_id.id,
                        "company_id": row.company_id.id,
                        "level_id": row.next_level_id.id,
                        "overdue_amount": row.overdue_amount,
                    }
                )
                for row in rows
                if row.status in ("action", "waiting") and row.next_level_id
            ]
        return values

    def action_send(self):
        sent, skipped, whatsapp_only = 0, [], []
        for line in self.line_ids:
            level = line.level_id
            partner = line.partner_id.with_company(line.company_id)
            if not (level.send_email and level.mail_template_id):
                whatsapp_only.append(partner.display_name)
                continue
            if not partner.email:
                skipped.append(partner.display_name)
                continue
            level.mail_template_id.with_company(line.company_id).send_mail(partner.id)
            partner._athera_followup_done(level, "email", line.company_id)
            sent += 1
        message = self.env._("%s follow-up e-mail(s) sent.", sent)
        if skipped:
            message += " " + self.env._("No e-mail address: %s.", ", ".join(skipped))
        if whatsapp_only:
            message += " " + self.env._("Level without e-mail, use WhatsApp: %s.", ", ".join(whatsapp_only))
        skipped += whatsapp_only
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": self.env._("Payment Follow-up"),
                "message": message,
                "type": "warning" if skipped else "success",
                "next": {"type": "ir.actions.act_window_close"},
            },
        }


class AtheraFollowupSendLine(models.TransientModel):
    _name = "athera.followup.send.line"
    _description = "Send Follow-up Line"

    wizard_id = fields.Many2one("athera.followup.send", required=True, ondelete="cascade")
    partner_id = fields.Many2one("res.partner", string="Customer", required=True)
    email = fields.Char(related="partner_id.email")
    company_id = fields.Many2one("res.company", required=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    level_id = fields.Many2one("athera.followup.level", required=True)
    overdue_amount = fields.Monetary(readonly=True)
