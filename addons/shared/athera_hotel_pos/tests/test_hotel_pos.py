from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.athera_hotel.tests.test_hotel import D1, HotelCase


@tagged("post_install", "-at_install")
class TestHotelPos(HotelCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        bank = cls.env["account.journal"].search([("type", "=", "bank"), ("company_id", "=", cls.company.id)], limit=1)
        cls.bank = bank
        cls.bank_pm = cls.env["pos.payment.method"].create({"name": "QRIS", "type": "bank", "journal_id": bank.id})
        cls.room_pm = cls.env["pos.payment.method"].create(
            {"name": "Tagih ke kamar", "type": "pay_later", "athera_hotel_room_charge": True}
        )
        cls.config = cls.env["pos.config"].create(
            {"name": "Resto Hotel", "payment_method_ids": [Command.set((cls.bank_pm | cls.room_pm).ids)]}
        )
        cls.nasi = cls.env["product.product"].create(
            {
                "name": "Nasi Goreng",
                "type": "consu",
                "available_in_pos": True,
                "list_price": 40000,
                "taxes_id": [Command.set(cls.pbjt.ids)],
            }
        )

    def _session(self):
        self.config.open_ui()
        session = self.config.current_session_id
        session.set_opening_control(0, "")
        return session

    def _pos_order(self, session, partner, uuid):
        taxes = self.nasi.taxes_id.compute_all(40000, self.company.currency_id, 2, product=self.nasi)
        total = taxes["total_included"]
        self.env["pos.order"].sync_from_ui(
            [
                {
                    "uuid": uuid,
                    "name": f"Order {uuid}",
                    "session_id": session.id,
                    "company_id": self.company.id,
                    "partner_id": partner.id,
                    "pricelist_id": self.config.pricelist_id.id,
                    "user_id": self.env.uid,
                    "date_order": fields.Datetime.to_string(fields.Datetime.now()),
                    "amount_tax": total - taxes["total_excluded"],
                    "amount_total": total,
                    "amount_paid": total,
                    "amount_return": 0,
                    "lines": [
                        Command.create(
                            {
                                "product_id": self.nasi.id,
                                "qty": 2,
                                "price_unit": 40000,
                                "price_subtotal": taxes["total_excluded"],
                                "price_subtotal_incl": total,
                                "tax_ids": [Command.set(self.nasi.taxes_id.ids)],
                            }
                        )
                    ],
                    "payment_ids": [
                        Command.create(
                            {"amount": total, "name": fields.Datetime.now(), "payment_method_id": self.room_pm.id}
                        )
                    ],
                }
            ]
        )
        return self.env["pos.order"].search([("uuid", "=", uuid)])

    def _in_house(self):
        order = self._reservation([(self.deluxe, self.d101)], nights=1)
        order.action_confirm()
        self._checkin(order.athera_stay_ids)
        return order

    def _guest_open_receivable(self):
        lines = self.env["account.move.line"].search(
            [
                ("partner_id", "=", self.guest.id),
                ("account_id.account_type", "=", "asset_receivable"),
                ("parent_state", "=", "posted"),
            ]
        )
        return sum(lines.mapped("amount_residual"))

    def test_charge_to_room_settled_at_checkout_before_session_close(self):
        folio = self._in_house()
        session = self._session()
        pos_order = self._pos_order(session, self.guest, "hotel-pos-1")
        self.assertEqual(pos_order.athera_hotel_stay_id, folio.athera_stay_ids)
        self.assertEqual(pos_order.athera_hotel_charge, 88000)
        self.assertEqual(folio.athera_pos_order_count, 1)
        self.assertEqual(folio.athera_pos_charge_open, 88000)
        stranger = self.env["res.partner"].create({"name": "Bukan Tamu"})
        with self.assertRaises(UserError):
            self._pos_order(session, stranger, "hotel-pos-2")
        self._audit()
        wizard, confirm = self._checkout(folio, journal=self.bank)
        self.assertEqual(wizard.pos_charge_amount, 88000)
        self.assertEqual(wizard.amount_due, 550000 + 88000)
        confirm()
        self.assertTrue(pos_order.athera_hotel_payment_id)
        self.assertEqual(folio.athera_balance, 0)
        invoice_products = folio.invoice_ids.invoice_line_ids.product_id
        self.assertNotIn(self.nasi, invoice_products, "POS revenue is booked by the POS session only")
        result = session.close_session_from_ui()
        self.assertNotEqual(result.get("status"), False, result)
        self.assertEqual(session.state, "closed")
        self.assertAlmostEqual(self._guest_open_receivable(), 0, msg="POS receivable settled by the check-out payment")

    def test_charge_to_room_after_session_closed(self):
        folio = self._in_house()
        session = self._session()
        pos_order = self._pos_order(session, self.guest, "hotel-pos-3")
        session.close_session_from_ui()
        self.assertAlmostEqual(self._guest_open_receivable(), 88000)
        self.company.athera_hotel_date = D1
        self._audit()
        wizard, confirm = self._checkout(folio, journal=self.bank)
        self.assertEqual(wizard.amount_due, 550000 + 88000)
        confirm()
        self.assertTrue(pos_order.athera_hotel_payment_id)
        self.assertAlmostEqual(self._guest_open_receivable(), 0)
        self.assertEqual(folio.athera_hotel_status, "checked_out")
