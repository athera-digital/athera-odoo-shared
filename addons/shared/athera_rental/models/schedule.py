from odoo import fields, models, tools


class AtheraRentalSchedule(models.Model):
    """One row per rented order line: from pick-up to return plus preparation time (calendar, utilisation)."""

    _name = "athera.rental.schedule"
    _description = "Rental Schedule"
    _auto = False
    _order = "date_start"
    _rec_name = "name"

    name = fields.Char(readonly=True)
    order_id = fields.Many2one("sale.order", string="Rental Order", readonly=True)
    line_id = fields.Many2one("sale.order.line", string="Order Line", readonly=True)
    partner_id = fields.Many2one("res.partner", string="Customer", readonly=True)
    product_id = fields.Many2one("product.product", string="Product", readonly=True)
    user_id = fields.Many2one("res.users", string="Salesperson", readonly=True)
    company_id = fields.Many2one("res.company", readonly=True)
    date_start = fields.Datetime(string="Pick-up", readonly=True)
    date_return = fields.Datetime(string="Return", readonly=True)
    date_stop = fields.Datetime(string="Free Again", readonly=True, help="Return plus preparation time.")
    quantity = fields.Float(readonly=True, digits="Product Unit")
    rented_hours = fields.Float(string="Unit-Hours", readonly=True, help="Units × rented hours.")
    status = fields.Selection(
        [("booked", "Booked"), ("picked", "Picked Up"), ("late", "Late"), ("returned", "Returned")], readonly=True
    )

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(f"""
            CREATE VIEW {self._table} AS (
            SELECT l.id AS id, l.id AS line_id, so.id AS order_id,
                   so.name || ' · ' || COALESCE(pt.name->>'en_US', '') AS name,
                   so.partner_id, l.product_id, so.user_id, so.company_id,
                   so.athera_pickup_date AS date_start,
                   so.athera_return_date AS date_return,
                   so.athera_return_date + make_interval(secs => COALESCE(pt.athera_preparation_hours, 0) * 3600)
                       AS date_stop,
                   l.product_uom_qty AS quantity,
                   l.product_uom_qty * EXTRACT(EPOCH FROM (so.athera_return_date - so.athera_pickup_date)) / 3600
                       AS rented_hours,
                   so.athera_rental_status AS status
              FROM sale_order_line l
              JOIN sale_order so ON so.id = l.order_id
              JOIN product_product pp ON pp.id = l.product_id
              JOIN product_template pt ON pt.id = pp.product_tmpl_id
             WHERE l.athera_is_rental AND so.state = 'sale'
               AND so.athera_pickup_date IS NOT NULL AND so.athera_return_date IS NOT NULL
            )
        """)
