from odoo import fields, models
from odoo.tools import SQL

# One row per stay per night for confirmed, in-house and departed stays; revenue = untaxed price per night.
NIGHT_QUERY = """
                SELECT row_number() OVER () AS id,
                       night::date AS date,
                       s.id AS stay_id,
                       s.order_id,
                       s.company_id,
                       s.room_id,
                       s.room_type_id,
                       1 AS room_nights,
                       COALESCE(l.price_unit * (1 - COALESCE(l.discount, 0) / 100), 0) AS revenue,
                       COALESCE(l.price_unit * (1 - COALESCE(l.discount, 0) / 100), 0) AS adr
                  FROM athera_hotel_stay s
                  LEFT JOIN sale_order_line l ON l.id = s.sale_line_id
                 CROSS JOIN LATERAL generate_series(s.arrival, s.departure - 1, interval '1 day') AS night
                 WHERE s.state IN ('confirmed', 'checked_in', 'checked_out')
"""


class AtheraHotelNight(models.Model):
    """One row per stay per night: occupied room-nights and room revenue (untaxed)."""

    _name = "athera.hotel.night"
    _description = "Hotel Room Night"
    _auto = False
    _order = "date desc"

    date = fields.Date(readonly=True)
    stay_id = fields.Many2one("athera.hotel.stay", readonly=True)
    order_id = fields.Many2one("sale.order", string="Reservation", readonly=True)
    company_id = fields.Many2one("res.company", readonly=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    room_id = fields.Many2one("athera.hotel.room", readonly=True)
    room_type_id = fields.Many2one("product.product", string="Room Type", readonly=True)
    source = fields.Selection(related="order_id.athera_source", readonly=True)
    state = fields.Selection(related="stay_id.state", string="Stay Status", readonly=True)
    room_nights = fields.Integer(string="Room Nights", readonly=True)
    revenue = fields.Monetary(string="Room Revenue", readonly=True)
    adr = fields.Monetary(string="ADR", aggregator="avg", readonly=True, help="Average daily rate per sold room.")

    _depends = {
        "athera.hotel.stay": [
            "arrival",
            "departure",
            "state",
            "company_id",
            "room_id",
            "room_type_id",
            "order_id",
            "sale_line_id",
        ],
        "sale.order.line": ["price_unit", "discount"],
    }

    @property
    def _table_sql(self):
        return SQL("(%s)", SQL(NIGHT_QUERY), to_flush=super()._table_sql._sql_tuple[2])


class AtheraHotelDaily(models.Model):
    """One row per company per day: rooms available (active − out of order), rooms sold, revenue."""

    _name = "athera.hotel.daily"
    _description = "Hotel Occupancy per Day"
    _auto = False
    _order = "date desc"

    date = fields.Date(readonly=True)
    company_id = fields.Many2one("res.company", readonly=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    rooms_available = fields.Integer(string="Rooms Available", readonly=True)
    rooms_sold = fields.Integer(string="Rooms Sold", readonly=True)
    revenue = fields.Monetary(string="Room Revenue", readonly=True)
    occupancy = fields.Float(string="Occupancy (%)", aggregator="avg", readonly=True)
    adr = fields.Monetary(string="ADR", aggregator="avg", readonly=True)
    revpar = fields.Monetary(string="RevPAR", aggregator="avg", readonly=True)

    _depends = {
        **AtheraHotelNight._depends,
        "athera.hotel.room": ["active", "company_id"],
        "athera.hotel.room.block": ["room_id", "date_from", "date_to"],
    }

    @property
    def _table_sql(self):
        return SQL("(%s)", SQL(DAILY_QUERY), to_flush=super()._table_sql._sql_tuple[2])


DAILY_QUERY = f"""
                WITH bounds AS (
                    SELECT company_id, MIN(arrival) AS first_day, MAX(departure) - 1 AS last_day
                      FROM athera_hotel_stay
                     WHERE state IN ('confirmed', 'checked_in', 'checked_out')
                     GROUP BY company_id
                ), days AS (
                    SELECT b.company_id, d::date AS date
                      FROM bounds b
                     CROSS JOIN LATERAL generate_series(b.first_day, b.last_day, interval '1 day') AS d
                ), avail AS (
                    SELECT days.company_id, days.date,
                           (SELECT COUNT(*) FROM athera_hotel_room r
                             WHERE r.company_id = days.company_id AND r.active
                               AND NOT EXISTS (SELECT 1 FROM athera_hotel_room_block k
                                                WHERE k.room_id = r.id AND k.date_from <= days.date
                                                  AND k.date_to > days.date)) AS rooms_available
                      FROM days
                ), sold AS (
                    SELECT company_id, date, SUM(room_nights) AS rooms_sold, SUM(revenue) AS revenue
                      FROM ({NIGHT_QUERY}) AS nights
                     GROUP BY company_id, date
                )
                SELECT row_number() OVER () AS id,
                       a.date,
                       a.company_id,
                       a.rooms_available,
                       COALESCE(s.rooms_sold, 0) AS rooms_sold,
                       COALESCE(s.revenue, 0) AS revenue,
                       CASE WHEN a.rooms_available > 0
                            THEN 100.0 * COALESCE(s.rooms_sold, 0) / a.rooms_available ELSE 0 END AS occupancy,
                       CASE WHEN COALESCE(s.rooms_sold, 0) > 0 THEN s.revenue / s.rooms_sold ELSE 0 END AS adr,
                       CASE WHEN a.rooms_available > 0
                            THEN COALESCE(s.revenue, 0) / a.rooms_available ELSE 0 END AS revpar
                  FROM avail a
                  LEFT JOIN sold s ON s.company_id = a.company_id AND s.date = a.date
"""
