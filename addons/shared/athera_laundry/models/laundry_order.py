import re
from datetime import timedelta
from urllib.parse import quote

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_amount

STATES = [
    ("received", "Diterima"),
    ("washing", "Dicuci"),
    ("ironing", "Disetrika"),
    ("ready", "Siap diambil"),
    ("done", "Diambil"),
    ("cancel", "Batal"),
]
FLOW = ["received", "washing", "ironing", "ready", "done"]


def wa_phone(phone):
    """Digits for wa.me: 08… / +62 8… / 8… → 628…; empty when it cannot be a phone number."""
    digits = re.sub(r"\D", "", phone or "")
    if digits.startswith("0"):
        digits = "62" + digits[1:]
    elif digits.startswith("8"):
        digits = "62" + digits
    return digits if 10 <= len(digits) <= 15 else ""


class AtheraLaundryOrder(models.Model):
    _name = "athera.laundry.order"
    _description = "Laundry order"
    _inherit = ["mail.thread"]
    _order = "date_promised, id"
    _check_company_auto = True

    name = fields.Char(string="Nomor tiket", required=True, readonly=True, copy=False, default="/")
    sale_order_id = fields.Many2one(
        "sale.order", string="Sales order", required=True, ondelete="restrict", index=True, check_company=True
    )
    company_id = fields.Many2one(related="sale_order_id.company_id", store=True, index=True)
    currency_id = fields.Many2one(related="sale_order_id.currency_id")
    partner_id = fields.Many2one(related="sale_order_id.partner_id", store=True, index=True, string="Pelanggan")
    phone = fields.Char(related="partner_id.phone", string="Telepon")
    service_level_id = fields.Many2one(
        "athera.laundry.service.level", string="Layanan", required=True, check_company=True
    )
    date_received = fields.Datetime(string="Diterima", required=True, default=fields.Datetime.now)
    date_promised = fields.Datetime(
        string="Janji selesai", compute="_compute_date_promised", store=True, readonly=False, index=True
    )
    date_ready = fields.Datetime(string="Siap sejak", readonly=True, copy=False)
    date_done = fields.Datetime(string="Diambil pada", readonly=True, copy=False)
    state = fields.Selection(
        STATES, string="Tahap", required=True, default="received", tracking=True, group_expand=True, index=True
    )
    weight_kg = fields.Float(string="Berat (kg)", compute="_compute_quantities", store=True, digits=(16, 2))
    item_count = fields.Integer(string="Potong", compute="_compute_quantities", store=True)
    bag_count = fields.Integer(string="Jumlah kantong/label", default=1)
    amount_due = fields.Monetary(related="sale_order_id.amount_unpaid", string="Sisa tagihan")
    note = fields.Text(string="Catatan (noda, kerusakan, permintaan)")

    _bag_count_positive = models.Constraint("CHECK(bag_count > 0)", "Jumlah kantong minimal 1.")

    @api.depends("service_level_id", "date_received", "company_id")
    def _compute_date_promised(self):
        for order in self:
            if order.service_level_id and order.date_received:
                order.date_promised = order.service_level_id.promised_date(
                    order.date_received, order.company_id or self.env.company
                )

    @api.depends(
        "sale_order_id.order_line.product_uom_qty",
        "sale_order_id.order_line.product_uom_id",
        "sale_order_id.order_line.product_id.athera_laundry_item",
    )
    def _compute_quantities(self):
        kg = self.env.ref("uom.product_uom_kgm")
        for order in self:
            weight = items = 0.0
            for line in order.sale_order_id.order_line.filtered(lambda sol: sol.product_id.athera_laundry_item):
                if line.product_uom_id._has_common_reference(kg):
                    weight += line.product_uom_id._compute_quantity(line.product_uom_qty, kg, round=False)
                else:
                    items += line.product_uom_qty
            order.weight_kg = weight
            order.item_count = round(items)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "/") == "/":
                vals["name"] = self.env["ir.sequence"].next_by_code("athera.laundry.order") or "/"
        return super().create(vals_list)

    def write(self, vals):
        if "state" in vals:
            new = vals["state"]
            for order in self:
                if order.state in ("done", "cancel") and new != order.state:
                    raise UserError(
                        _(
                            "Order %(name)s sudah %(state)s; tahapnya tidak bisa diubah lagi.",
                            name=order.name,
                            state=dict(STATES)[order.state],
                        )
                    )
                if new == "done" and order.state != "ready":
                    raise UserError(_("Order %s harus Siap diambil dulu sebelum Diambil.", order.name))
            now = fields.Datetime.now()
            vals = dict(vals)
            if new == "ready":
                vals.setdefault("date_ready", now)
            elif new == "done":
                vals.setdefault("date_done", now)
            elif new != "cancel":
                vals["date_ready"] = False
        return super().write(vals)

    def unlink(self):
        if any(order.state != "cancel" for order in self):
            raise UserError(_("Batalkan order laundry dulu sebelum dihapus."))
        return super().unlink()

    # ------------------------------------------------------------------ stage buttons
    def action_next_stage(self):
        for order in self:
            if order.state not in FLOW[:2]:
                raise UserError(_("Order %s tidak bisa maju ke tahap berikutnya dari sini.", order.name))
            order.state = FLOW[FLOW.index(order.state) + 1]
        return True

    def action_ready(self):
        if any(order.state not in FLOW[:3] for order in self):
            raise UserError(_("Hanya order yang sedang diproses yang bisa ditandai Siap diambil."))
        self.write({"state": "ready"})
        if len(self) == 1 and wa_phone(self.phone):
            return self.action_whatsapp()
        return True

    def action_done(self):
        self.write({"state": "done"})
        return True

    def action_cancel(self):
        self.write({"state": "cancel"})
        return True

    # ------------------------------------------------------------------ WhatsApp click-to-chat
    def _whatsapp_text(self):
        self.ensure_one()
        lines = [
            _("Halo %s,", self.partner_id.name),
            _(
                "cucian Anda dengan nomor tiket %(ticket)s sudah siap diambil di %(shop)s.",
                ticket=self.name,
                shop=self.company_id.name,
            ),
        ]
        if self.currency_id.compare_amounts(self.amount_due, 0) > 0:
            lines.append(_("Sisa tagihan: %s.", format_amount(self.env, self.amount_due, self.currency_id)))
        lines.append(_("Terima kasih."))
        return "\n".join(lines)

    def whatsapp_url(self):
        self.ensure_one()
        phone = wa_phone(self.phone)
        if not phone:
            raise UserError(_("Nomor telepon pelanggan %s kosong atau tidak valid.", self.partner_id.name))
        return f"https://wa.me/{phone}?text={quote(self._whatsapp_text(), safe='')}"

    def action_whatsapp(self):
        return {"type": "ir.actions.act_url", "target": "new", "url": self.whatsapp_url()}

    # ------------------------------------------------------------------ unclaimed
    @api.model
    def unclaimed(self, company_id=None):
        """Ready orders not picked up for more than the company's limit, oldest first, with balance due."""
        company = self.env["res.company"].browse(company_id) if company_id else self.env.company
        company.check_access("read")
        limit = fields.Datetime.now() - timedelta(days=company.athera_laundry_unclaimed_days)
        orders = self.search(
            [("company_id", "=", company.id), ("state", "=", "ready"), ("date_ready", "<", limit)],
            order="date_ready, id",
        )
        now = fields.Datetime.now()
        return [
            {
                "id": order.id,
                "ticket": order.name,
                "partner": order.partner_id.name,
                "phone": order.phone or "",
                "date_ready": fields.Datetime.to_string(order.date_ready),
                "days_waiting": (now - order.date_ready).days,
                "amount_due": order.amount_due,
            }
            for order in orders
        ]

    @api.model
    def action_open_unclaimed(self):
        ids = [row["id"] for row in self.unclaimed()]
        return {
            "type": "ir.actions.act_window",
            "name": _("Belum diambil (> %s hari)", self.env.company.athera_laundry_unclaimed_days),
            "res_model": self._name,
            "view_mode": "list,form",
            "domain": [("id", "in", ids)],
            "context": {"create": False},
        }

    def action_print_label(self):
        return self.env.ref("athera_laundry.action_report_label").report_action(self)
