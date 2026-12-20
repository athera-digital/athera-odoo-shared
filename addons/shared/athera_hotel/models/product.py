from datetime import timedelta

from odoo import Command, api, fields, models
from odoo.exceptions import ValidationError

ACTIVE_STAY_STATES = ("confirmed", "checked_in")


class ProductTemplate(models.Model):
    _inherit = "product.template"

    athera_is_room_type = fields.Boolean(string="Room Type", help="A hotel room type, sold per night.")
    athera_capacity_adults = fields.Integer(string="Adults", default=2)
    athera_capacity_children = fields.Integer(string="Children", default=1)
    athera_extra_bed_price = fields.Monetary(string="Extra Bed per Night", currency_field="currency_id")
    athera_room_ids = fields.One2many("athera.hotel.room", "room_type_id", string="Rooms")
    athera_room_count = fields.Integer(string="Room Count", compute="_compute_athera_room_count")

    @api.depends("athera_room_ids")
    def _compute_athera_room_count(self):
        for product in self:
            product.athera_room_count = len(product.athera_room_ids)

    @api.onchange("athera_is_room_type")
    def _onchange_athera_is_room_type(self):
        if self.athera_is_room_type:
            self.type = "service"
            self.invoice_policy = "delivery"
            self.sale_ok = True
            self._athera_add_pbjt_tax()

    def _athera_add_pbjt_tax(self):
        for product in self:
            company = product.company_id or self.env.company
            tax = company.athera_pbjt_tax_id
            if tax and tax not in product.taxes_id:
                product.taxes_id = [Command.link(tax.id)]

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("athera_is_room_type"):
                vals.update(type="service", invoice_policy="delivery", sale_ok=True)
                company = self.env["res.company"].browse(vals.get("company_id")) or self.env.company
                if "taxes_id" not in vals and company.athera_pbjt_tax_id:
                    # PBJT replaces the default sales tax; a PKP hotel adds PPN by hand.
                    vals["taxes_id"] = [Command.set(company.athera_pbjt_tax_id.ids)]
        products = super().create(vals_list)
        products.filtered("athera_is_room_type")._athera_add_pbjt_tax()
        return products

    def write(self, vals):
        if vals.get("athera_is_room_type"):
            vals = {**vals, "type": "service", "invoice_policy": "delivery", "sale_ok": True}
        result = super().write(vals)
        if vals.get("athera_is_room_type"):
            self._athera_add_pbjt_tax()
        return result

    @api.constrains("athera_is_room_type", "type", "invoice_policy")
    def _check_athera_room_type(self):
        for product in self.filtered("athera_is_room_type"):
            if product.type != "service" or product.invoice_policy != "delivery":
                raise ValidationError(
                    self.env._("Room type %s must be a service invoiced on delivered nights.", product.display_name)
                )

    def action_athera_view_rooms(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Rooms"),
            "res_model": "athera.hotel.room",
            "view_mode": "list,form",
            "domain": [("room_type_id", "=", self.id)],
            "context": {"default_room_type_id": self.id},
        }

    # ------------------------------------------------------------------ availability

    def _athera_nights(self, date_from, date_to):
        return [date_from + timedelta(days=i) for i in range((date_to - date_from).days)]

    def _athera_free_by_night(self, date_from, date_to, exclude_stays=None):
        """Free rooms of this type per night of [date_from, date_to): active rooms − blocked − active stays."""
        self.ensure_one()
        rooms = self.env["athera.hotel.room"].sudo().search([("room_type_id", "=", self.id)])
        blocks = (
            self.env["athera.hotel.room.block"]
            .sudo()
            .search([("room_id", "in", rooms.ids), ("date_from", "<", date_to), ("date_to", ">", date_from)])
        )
        stays = (
            self.env["athera.hotel.stay"]
            .sudo()
            .search(
                [
                    ("room_type_id.product_tmpl_id", "=", self.id),
                    ("state", "in", ACTIVE_STAY_STATES),
                    ("arrival", "<", date_to),
                    ("departure", ">", date_from),
                    ("id", "not in", (exclude_stays or self.env["athera.hotel.stay"]).ids),
                ]
            )
        )
        free = {}
        for night in self._athera_nights(date_from, date_to):
            blocked = blocks.filtered(lambda b, n=night: b.date_from <= n < b.date_to).room_id
            taken = stays.filtered(lambda s, n=night: s.arrival <= n < s.departure)
            free[night] = len(rooms - blocked) - len(taken)
        return free

    def _athera_free_rooms(self, date_from, date_to, exclude_stays=None):
        """Lowest number of free rooms of this type over the period."""
        free = self._athera_free_by_night(date_from, date_to, exclude_stays)
        return min(free.values()) if free else 0
