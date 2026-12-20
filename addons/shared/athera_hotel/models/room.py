from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError

HK_STATUSES = [("clean", "Clean"), ("dirty", "Dirty"), ("inspected", "Inspected")]


class AtheraHotelRoomTag(models.Model):
    _name = "athera.hotel.room.tag"
    _description = "Room Feature"
    _order = "name"

    name = fields.Char(required=True, translate=True)
    color = fields.Integer()

    _name_unique = models.Constraint("UNIQUE(name)", "This feature already exists.")


class AtheraHotelRoom(models.Model):
    _name = "athera.hotel.room"
    _description = "Hotel Room"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "floor, name"
    _check_company_auto = True

    name = fields.Char(string="Room Number", required=True, tracking=True)
    floor = fields.Char(default="1")
    room_type_id = fields.Many2one(
        "product.template",
        string="Room Type",
        required=True,
        check_company=True,
        domain="[('athera_is_room_type', '=', True)]",
        tracking=True,
    )
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    tag_ids = fields.Many2many("athera.hotel.room.tag", string="Features")
    hk_status = fields.Selection(HK_STATUSES, string="Housekeeping", default="clean", required=True, tracking=True)
    active = fields.Boolean(default=True)
    note = fields.Text()
    block_ids = fields.One2many("athera.hotel.room.block", "room_id", string="Out of Order")
    stay_ids = fields.One2many("athera.hotel.stay", "room_id", string="Stays")
    stay_count = fields.Integer(compute="_compute_stay_count")
    current_stay_id = fields.Many2one("athera.hotel.stay", string="Current Guest Stay", compute="_compute_board")
    board_status = fields.Selection(
        [*HK_STATUSES, ("out_of_order", "Out of Order"), ("occupied", "Occupied")],
        string="Room Status",
        compute="_compute_board",
    )
    arrival_today = fields.Boolean(string="Arriving Today", compute="_compute_board", search="_search_arrival_today")
    departure_today = fields.Boolean(
        string="Departing Today", compute="_compute_board", search="_search_departure_today"
    )

    _name_company_unique = models.Constraint("UNIQUE(name, company_id)", "Room numbers must be unique per hotel.")

    def _compute_stay_count(self):
        groups = dict(
            self.env["athera.hotel.stay"]._read_group([("room_id", "in", self.ids)], ["room_id"], ["__count"])
        )
        for room in self:
            room.stay_count = groups.get(room, 0)

    def _hotel_date(self):
        return self.company_id.athera_hotel_date or fields.Date.context_today(self)

    def _compute_board(self):
        Stay = self.env["athera.hotel.stay"].sudo()
        for room in self:
            today = room._hotel_date()
            stay = Stay.search([("room_id", "=", room.id), ("state", "=", "checked_in")], limit=1)
            blocked = room.block_ids.filtered(lambda b, d=today: b.date_from <= d < b.date_to)
            room.current_stay_id = stay
            room.board_status = "occupied" if stay else "out_of_order" if blocked else room.hk_status
            room.arrival_today = bool(
                Stay.search_count([("room_id", "=", room.id), ("state", "=", "confirmed"), ("arrival", "=", today)])
            )
            room.departure_today = bool(stay and stay.departure <= today)

    def _search_arrival_today(self, operator, value):
        stays = self.env["athera.hotel.stay"].sudo().search([("state", "=", "confirmed"), ("room_id", "!=", False)])
        ids = stays.filtered(lambda s: s.arrival == s.company_id.athera_hotel_date).room_id.ids
        return [("id", "in" if bool(value) == (operator in ("=", "in")) else "not in", ids)]

    def _search_departure_today(self, operator, value):
        stays = self.env["athera.hotel.stay"].sudo().search([("state", "=", "checked_in")])
        ids = stays.filtered(lambda s: s.departure <= s.company_id.athera_hotel_date).room_id.ids
        return [("id", "in" if bool(value) == (operator in ("=", "in")) else "not in", ids)]

    @api.constrains("room_type_id")
    def _check_room_type(self):
        for room in self:
            if not room.room_type_id.athera_is_room_type:
                raise ValidationError(self.env._("%s is not a room type.", room.room_type_id.display_name))

    def _athera_is_free(self, date_from, date_to, exclude_stays=None):
        """True when the room has no active stay and no out-of-order block in [date_from, date_to)."""
        self.ensure_one()
        clash = (
            self.env["athera.hotel.stay"]
            .sudo()
            .search_count(
                [
                    ("room_id", "=", self.id),
                    ("state", "in", ("confirmed", "checked_in")),
                    ("arrival", "<", date_to),
                    ("departure", ">", date_from),
                    ("id", "not in", (exclude_stays or self.env["athera.hotel.stay"]).ids),
                ]
            )
        )
        blocked = self.block_ids.filtered(lambda b: b.date_from < date_to and b.date_to > date_from)
        return not clash and not blocked

    def _athera_set_status(self, status):
        if status == "inspected" and not self.env.user.has_group("athera_hotel.group_manager"):
            raise AccessError(self.env._("Only a hotel manager can mark a room inspected."))
        self.sudo().write({"hk_status": status})
        if status != "dirty":
            self.sudo().activity_ids.filtered(
                lambda a: a.activity_type_id == self.env.ref("athera_hotel.activity_clean_room")
            ).action_done()
        return True

    def action_set_clean(self):
        return self._athera_set_status("clean")

    def action_set_dirty(self):
        return self._athera_set_status("dirty")

    def action_set_inspected(self):
        return self._athera_set_status("inspected")

    def action_view_stays(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Stays"),
            "res_model": "athera.hotel.stay",
            "view_mode": "list,form",
            "domain": [("room_id", "=", self.id)],
        }


class AtheraHotelRoomBlock(models.Model):
    _name = "athera.hotel.room.block"
    _description = "Room Out of Order"
    _order = "date_from desc"
    _check_company_auto = True

    room_id = fields.Many2one("athera.hotel.room", required=True, ondelete="cascade", check_company=True)
    company_id = fields.Many2one(related="room_id.company_id", store=True)
    date_from = fields.Date(string="From", required=True, default=fields.Date.context_today)
    date_to = fields.Date(string="Until", required=True, help="First date the room is available again.")
    reason = fields.Char(required=True)

    @api.constrains("date_from", "date_to", "room_id")
    def _check_dates(self):
        for block in self:
            if block.date_to <= block.date_from:
                raise ValidationError(self.env._("The out-of-order period must end after it starts."))
            clash = self.env["athera.hotel.stay"].search_count(
                [
                    ("room_id", "=", block.room_id.id),
                    ("state", "in", ("confirmed", "checked_in")),
                    ("arrival", "<", block.date_to),
                    ("departure", ">", block.date_from),
                ]
            )
            if clash:
                raise ValidationError(
                    self.env._("Room %s has guests in this period: move them first.", block.room_id.name)
                )
