import io

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import format_date

STAY_STATES = [
    ("draft", "Quotation"),
    ("confirmed", "Confirmed"),
    ("checked_in", "Checked In"),
    ("checked_out", "Checked Out"),
    ("no_show", "No-show"),
    ("cancel", "Cancelled"),
]
ID_TYPES = [("ktp", "KTP"), ("passport", "Passport"), ("sim", "Driving Licence"), ("other", "Other")]
GUEST_ID_GROUPS = "athera_hotel.group_receptionist"


class AtheraHotelStay(models.Model):
    """One room (or room type before assignment) for one period of a reservation."""

    _name = "athera.hotel.stay"
    _description = "Hotel Stay"
    _inherit = ["mail.thread"]
    _order = "arrival desc, id desc"
    _check_company_auto = True

    name = fields.Char(compute="_compute_name", store=True)
    order_id = fields.Many2one(
        "sale.order", string="Reservation", required=True, ondelete="cascade", index=True, check_company=True
    )
    company_id = fields.Many2one(related="order_id.company_id", store=True, index=True)
    currency_id = fields.Many2one(related="order_id.currency_id")
    partner_id = fields.Many2one(related="order_id.partner_id", string="Booker", store=True)
    source = fields.Selection(related="order_id.athera_source", store=True)
    room_type_id = fields.Many2one(
        "product.product",
        string="Room Type",
        required=True,
        check_company=True,
        domain="[('product_tmpl_id.athera_is_room_type', '=', True)]",
    )
    room_id = fields.Many2one(
        "athera.hotel.room",
        string="Room",
        check_company=True,
        domain="[('room_type_id', '=', room_type_tmpl_id)]",
        tracking=True,
    )
    room_type_tmpl_id = fields.Many2one(related="room_type_id.product_tmpl_id")
    arrival = fields.Date(required=True, tracking=True)
    departure = fields.Date(required=True, tracking=True)
    nights = fields.Integer(compute="_compute_nights", store=True)
    adults = fields.Integer(default=1)
    children = fields.Integer()
    extra_bed = fields.Boolean(string="Extra Bed")
    state = fields.Selection(STAY_STATES, default="draft", required=True, tracking=True, index=True)
    guest_id = fields.Many2one("res.partner", string="Main Guest", tracking=True)
    other_guests = fields.Char(string="Other Guests")
    id_type = fields.Selection(ID_TYPES, string="ID Type", groups=GUEST_ID_GROUPS)
    id_number = fields.Char(string="ID Number", groups=GUEST_ID_GROUPS)
    birth_date = fields.Date(groups=GUEST_ID_GROUPS)
    nationality_id = fields.Many2one("res.country", string="Nationality")
    is_foreign = fields.Boolean(string="Foreign Guest", compute="_compute_is_foreign", store=True)
    id_document = fields.Binary(string="ID Scan / Photo", attachment=True, groups=GUEST_ID_GROUPS)
    id_document_name = fields.Char(groups=GUEST_ID_GROUPS)
    sale_line_id = fields.Many2one("sale.order.line", string="Folio Line", readonly=True, copy=False)
    price_night = fields.Float(
        string="Price per Night", related="sale_line_id.price_unit", groups="sales_team.group_sale_salesman"
    )
    nights_posted = fields.Integer(string="Nights Posted", readonly=True, copy=False)
    checkin_date = fields.Datetime(string="Checked In At", readonly=True, copy=False)
    checkout_date = fields.Datetime(string="Checked Out At", readonly=True, copy=False)
    apoa_reported_date = fields.Datetime(string="Reported to Imigrasi", readonly=True, copy=False)
    apoa_reported_uid = fields.Many2one("res.users", string="Reported By", readonly=True, copy=False)
    special_request = fields.Text(related="order_id.athera_special_request")

    @api.depends("order_id.name", "room_id.name", "room_type_id.name")
    def _compute_name(self):
        for stay in self:
            stay.name = f"{stay.order_id.name or ''} · {stay.room_id.name or stay.room_type_id.name or ''}"

    @api.depends("arrival", "departure")
    def _compute_nights(self):
        for stay in self:
            stay.nights = (stay.departure - stay.arrival).days if stay.arrival and stay.departure else 0

    @api.depends("nationality_id", "company_id.country_id")
    def _compute_is_foreign(self):
        for stay in self:
            stay.is_foreign = bool(stay.nationality_id) and stay.nationality_id != stay.company_id.country_id

    @api.onchange("order_id")
    def _onchange_order_id(self):
        if self.order_id and not self.arrival:
            self.arrival = self.order_id.athera_arrival
            self.departure = self.order_id.athera_departure

    @api.constrains("arrival", "departure")
    def _check_dates(self):
        for stay in self:
            if stay.departure <= stay.arrival:
                raise ValidationError(self.env._("Departure must be after arrival (%s).", stay.display_name))

    @api.constrains("room_id", "room_type_id")
    def _check_room_type(self):
        for stay in self.filtered("room_id"):
            if stay.room_id.room_type_id != stay.room_type_id.product_tmpl_id:
                raise ValidationError(
                    self.env._("Room %(room)s is not a %(type)s.", room=stay.room_id.name, type=stay.room_type_id.name)
                )

    @api.constrains("room_id", "arrival", "departure", "state")
    def _check_double_booking(self):
        """A room is never booked twice for the same night, not even by a manager."""
        for stay in self.filtered(lambda s: s.room_id and s.state in ("confirmed", "checked_in")):
            if not stay.room_id._athera_is_free(stay.arrival, stay.departure, exclude_stays=stay):
                raise ValidationError(
                    self.env._(
                        "Room %(room)s is already taken or out of order between %(start)s and %(end)s.",
                        room=stay.room_id.name,
                        start=format_date(self.env, stay.arrival),
                        end=format_date(self.env, stay.departure),
                    )
                )

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and (
            any(vals.get("state", "draft") != "draft" for vals in vals_list)
            or self.env.context.get("default_state", "draft") != "draft"
        ):
            raise AccessError(self.env._("The status is changed by the action buttons only."))
        for vals in vals_list:
            order = self.env["sale.order"].browse(vals.get("order_id"))
            vals.setdefault("arrival", order.athera_arrival)
            vals.setdefault("departure", order.athera_departure)
            if order.state == "sale":
                vals.setdefault("state", "confirmed")
        stays = super().create(vals_list)
        stays._athera_sync_line()
        return stays

    def write(self, vals):
        if "state" in vals and not self.env.su:
            raise AccessError(self.env._("The status is changed by the action buttons only."))
        result = super().write(vals)
        if {"room_type_id", "room_id", "arrival", "departure", "extra_bed"} & set(vals):
            self._athera_sync_line()
        return result

    def unlink(self):
        if any(stay.state not in ("draft", "cancel") for stay in self):
            raise UserError(self.env._("Cancel the reservation instead of deleting a confirmed stay."))
        lines = self.sale_line_id
        result = super().unlink()
        lines.filtered(lambda line: line.order_id.state in ("draft", "sent")).unlink()
        return result

    # ------------------------------------------------------------------ folio line

    def _athera_price(self):
        """Price per night from the reservation's pricelist on the arrival date (+ extra bed)."""
        self.ensure_one()
        order = self.order_id
        product = self.room_type_id
        if order.pricelist_id:
            price = order.pricelist_id._get_product_price(product, 1.0, currency=order.currency_id, date=self.arrival)
        else:
            price = product.lst_price
        if self.extra_bed:
            price += product.athera_extra_bed_price
        return price

    def _athera_line_label(self):
        self.ensure_one()
        label = self.room_type_id.name
        if self.room_id:
            label += self.env._(" · room %s", self.room_id.name)
        label += self.env._(
            " · %(start)s – %(end)s (%(nights)s night(s))",
            start=format_date(self.env, self.arrival),
            end=format_date(self.env, self.departure),
            nights=self.nights,
        )
        if self.extra_bed:
            label += self.env._(" · extra bed")
        return label

    def _athera_sync_line(self):
        """One folio line per stay: room type, quantity = nights, price fixed while the folio is a quotation."""
        for stay in self.filtered(lambda s: s.state in ("draft", "confirmed", "checked_in")):
            quotation = stay.order_id.state in ("draft", "sent")
            values = {"name": stay._athera_line_label(), "product_uom_qty": stay.nights}
            if not stay.sale_line_id:
                price = stay._athera_price()
                stay.sale_line_id = self.env["sale.order.line"].create(
                    {
                        **values,
                        "order_id": stay.order_id.id,
                        "product_id": stay.room_type_id.id,
                        "price_unit": price,
                        "technical_price_unit": price,
                    }
                )
                continue
            if quotation:
                price = stay._athera_price()
                values.update(product_id=stay.room_type_id.id, price_unit=price, technical_price_unit=price)
            stay.sale_line_id.write(values)

    # ------------------------------------------------------------------ actions

    def action_checkin(self):
        self.ensure_one()
        wizard = self.env["athera.hotel.checkin.wizard"].create({"stay_id": self.id})
        return wizard._action_open()

    def action_checkout(self):
        return self.order_id.with_context(athera_stay_ids=self.ids).action_athera_checkout()

    def action_add_charge(self):
        """Add an extra (minibar, laundry, transport…) to the folio, labelled with the room."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Add Charge"),
            "res_model": "sale.order.line",
            "view_mode": "form",
            "views": [(self.env.ref("athera_hotel.view_charge_form").id, "form")],
            "target": "new",
            "context": {
                "default_order_id": self.order_id.id,
                "default_athera_stay_id": self.id,
            },
        }

    def action_registration_card(self):
        return self.env.ref("athera_hotel.action_report_registration").report_action(self)

    def action_open_reservation(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "sale.order",
            "res_id": self.order_id.id,
            "view_mode": "form",
        }

    # ------------------------------------------------------------------ foreign guests (APOA)

    def action_apoa_mark_reported(self):
        self.write({"apoa_reported_date": fields.Datetime.now(), "apoa_reported_uid": self.env.uid})
        return True

    def action_apoa_export(self):
        """XLSX of foreign guests for the Imigrasi APOA report (filled in by hand in the APOA application)."""
        import xlsxwriter

        stays = self.sudo() if self else self.search([("is_foreign", "=", True), ("state", "!=", "cancel")])
        stays = stays.filtered("is_foreign")
        buffer = io.BytesIO()
        book = xlsxwriter.Workbook(buffer, {"in_memory": True})
        sheet = book.add_worksheet(self.env._("Foreign Guests"))
        bold = book.add_format({"bold": True})
        date_format = book.add_format({"num_format": "dd/mm/yyyy"})
        headers = [
            self.env._("Name"),
            self.env._("Nationality"),
            self.env._("Passport Number"),
            self.env._("Birth Date"),
            self.env._("Arrival"),
            self.env._("Departure"),
            self.env._("Room"),
            self.env._("Reservation"),
            self.env._("Reported"),
        ]
        sheet.write_row(0, 0, headers, bold)
        for row, stay in enumerate(stays.sorted("arrival"), start=1):
            sheet.write(row, 0, stay.guest_id.name or "")
            sheet.write(row, 1, stay.nationality_id.name or "")
            sheet.write_string(row, 2, stay.id_number or "")
            if stay.birth_date:
                sheet.write_datetime(row, 3, fields.Datetime.to_datetime(stay.birth_date), date_format)
            sheet.write_datetime(row, 4, fields.Datetime.to_datetime(stay.arrival), date_format)
            sheet.write_datetime(row, 5, fields.Datetime.to_datetime(stay.departure), date_format)
            sheet.write(row, 6, stay.room_id.name or "")
            sheet.write(row, 7, stay.order_id.name)
            sheet.write(row, 8, self.env._("Yes") if stay.apoa_reported_date else self.env._("No"))
        sheet.set_column(0, 8, 18)
        book.close()
        attachment = self.env["ir.attachment"].create(
            {
                "name": f"tamu-asing-{fields.Date.context_today(self)}.xlsx",
                "raw": buffer.getvalue(),
            }
        )
        return {
            "type": "ir.actions.act_url",
            "url": f"/web/content/{attachment.id}?download=true",
            "target": "self",
        }
