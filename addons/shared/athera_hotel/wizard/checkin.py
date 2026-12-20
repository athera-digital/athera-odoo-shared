from odoo import api, fields, models
from odoo.exceptions import UserError

from ..models.stay import ID_TYPES


class AtheraHotelCheckinWizard(models.TransientModel):
    _name = "athera.hotel.checkin.wizard"
    _description = "Check-in"

    stay_id = fields.Many2one("athera.hotel.stay", required=True, ondelete="cascade")
    order_id = fields.Many2one(related="stay_id.order_id")
    company_id = fields.Many2one(related="stay_id.company_id")
    currency_id = fields.Many2one(related="stay_id.currency_id")
    room_type_id = fields.Many2one(related="stay_id.room_type_id")
    arrival = fields.Date(related="stay_id.arrival")
    departure = fields.Date(related="stay_id.departure")
    available_room_ids = fields.Many2many("athera.hotel.room", compute="_compute_available_room_ids")
    room_id = fields.Many2one("athera.hotel.room", domain="[('id', 'in', available_room_ids)]")
    room_dirty = fields.Boolean(compute="_compute_room_dirty")
    confirm_dirty = fields.Boolean(string="Check in to a room not yet clean")
    guest_id = fields.Many2one("res.partner", string="Main Guest")
    other_guests = fields.Char()
    id_type = fields.Selection(ID_TYPES, string="ID Type", required=True, default="ktp")
    id_number = fields.Char(string="ID / Passport Number")
    nationality_id = fields.Many2one("res.country", string="Nationality")
    birth_date = fields.Date()
    id_document = fields.Binary(string="ID Scan / Photo")
    id_document_name = fields.Char()
    is_foreign = fields.Boolean(compute="_compute_is_foreign")
    deposit_amount = fields.Monetary(string="Deposit")
    journal_id = fields.Many2one(
        "account.journal",
        string="Paid With",
        domain="[('type', 'in', ('cash', 'bank')), ('company_id', '=', company_id)]",
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            stay = self.env["athera.hotel.stay"].browse(vals.get("stay_id"))
            guest = stay.guest_id or (stay.partner_id if not stay.partner_id.is_company else stay.partner_id.browse())
            vals.setdefault("guest_id", guest.id or stay.partner_id.id)
            vals.setdefault("other_guests", stay.other_guests)
            country = stay.nationality_id or guest.country_id or stay.company_id.country_id
            vals.setdefault("nationality_id", country.id)
        wizards = super().create(vals_list)
        for wizard in wizards.filtered(lambda w: not w.room_id):
            wizard.room_id = wizard.stay_id.room_id or wizard.available_room_ids[:1]
        return wizards

    def _action_open(self):
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Check-in"),
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    @api.depends("stay_id")
    def _compute_available_room_ids(self):
        for wizard in self:
            stay = wizard.stay_id
            rooms = self.env["athera.hotel.room"].search([("room_type_id", "=", stay.room_type_id.product_tmpl_id.id)])
            free = rooms.filtered(lambda r, s=stay: r._athera_is_free(s.arrival, s.departure, exclude_stays=s))
            # Clean or inspected rooms first.
            wizard.available_room_ids = free.sorted(lambda r: (r.hk_status == "dirty", r.floor or "", r.name))

    @api.depends("room_id")
    def _compute_room_dirty(self):
        for wizard in self:
            wizard.room_dirty = wizard.room_id.hk_status == "dirty"

    @api.depends("nationality_id")
    def _compute_is_foreign(self):
        for wizard in self:
            wizard.is_foreign = bool(wizard.nationality_id) and wizard.nationality_id != wizard.company_id.country_id

    @api.onchange("guest_id")
    def _onchange_guest_id(self):
        if self.guest_id.country_id:
            self.nationality_id = self.guest_id.country_id

    @api.onchange("nationality_id")
    def _onchange_nationality_id(self):
        if self.is_foreign:
            self.id_type = "passport"

    def action_confirm(self):
        self.ensure_one()
        stay = self.stay_id
        if stay.state != "confirmed":
            raise UserError(self.env._("Only a confirmed stay can be checked in."))
        hotel_date = stay.company_id.athera_hotel_date
        if not (stay.arrival <= hotel_date < stay.departure):
            raise UserError(
                self.env._(
                    "Check-in is allowed from the arrival date while the stay lasts (hotel date %s). "
                    "For an early check-in change the arrival date first.",
                    hotel_date,
                )
            )
        if not self.room_id:
            raise UserError(self.env._("Choose a free room."))
        if not (self.guest_id and self.id_number and self.nationality_id):
            raise UserError(self.env._("Register the main guest: name, nationality and ID number."))
        if not self.room_id._athera_is_free(stay.arrival, stay.departure, exclude_stays=stay):
            raise UserError(self.env._("Room %s is not free for these nights.", self.room_id.name))
        if self.room_dirty and not self.confirm_dirty:
            raise UserError(self.env._("Room %s is not clean yet: tick the confirmation to use it.", self.room_id.name))
        if self.is_foreign and self.id_type != "passport":
            raise UserError(self.env._("A foreign guest registers with a passport (Imigrasi APOA report)."))
        if self.deposit_amount and not self.journal_id:
            raise UserError(self.env._("Choose how the deposit is paid."))
        stay.write(
            {
                "room_id": self.room_id.id,
                "guest_id": self.guest_id.id,
                "other_guests": self.other_guests,
                "id_type": self.id_type,
                "id_number": self.id_number,
                "nationality_id": self.nationality_id.id,
                "birth_date": self.birth_date,
                "id_document": self.id_document,
                "id_document_name": self.id_document_name,
                "state": "checked_in",
                "checkin_date": fields.Datetime.now(),
            }
        )
        if self.deposit_amount:
            self._create_deposit()
        return stay.action_registration_card()

    def _create_deposit(self):
        order = self.order_id
        before = order.invoice_ids
        self.env["sale.advance.payment.inv"].with_context(active_model="sale.order", active_ids=order.ids).create(
            {"advance_payment_method": "fixed", "fixed_amount": self.deposit_amount}
        ).create_invoices()
        invoice = order.invoice_ids - before
        invoice.action_post()
        order._athera_register_payment(
            invoice.line_ids.filtered(lambda line: line.account_id.account_type == "asset_receivable"), self.journal_id
        )
