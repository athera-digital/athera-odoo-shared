from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestAtheraApprovalsPurchase(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.buyer = new_test_user(
            cls.env, "apo_buyer", groups="purchase.group_purchase_manager", company_id=cls.company.id
        )
        cls.lead = new_test_user(cls.env, "apo_lead", groups="base.group_user", company_id=cls.company.id)
        cls.director = new_test_user(cls.env, "apo_director", groups="base.group_user", company_id=cls.company.id)
        cls.vendor_a = cls.env["res.partner"].create({"name": "Vendor A"})
        cls.vendor_b = cls.env["res.partner"].create({"name": "Vendor B"})
        cls.product_a = cls.env["product.product"].create(
            {"name": "Paper", "standard_price": 100, "seller_ids": [Command.create({"partner_id": cls.vendor_a.id})]}
        )
        cls.product_b = cls.env["product.product"].create(
            {"name": "Toner", "standard_price": 100, "seller_ids": [Command.create({"partner_id": cls.vendor_b.id})]}
        )
        cls.product_c = cls.env["product.product"].create({"name": "Chair", "standard_price": 100})
        cls.po_type = cls.env["athera.approval.category"].create(
            {
                "name": "PO Test",
                "code": "POT",
                "kind": "purchase_order",
                "has_amount": "required",
                "trigger_amount": 1000,
                "approver_ids": [
                    Command.create({"user_id": cls.lead.id, "level": 1, "required": True}),
                    Command.create({"user_id": cls.director.id, "level": 2, "required": True, "amount_min": 5000}),
                ],
            }
        )

    def _po(self, price, qty=1):
        return (
            self.env["purchase.order"]
            .with_user(self.buyer)
            .create(
                {
                    "partner_id": self.vendor_a.id,
                    "order_line": [
                        Command.create({"product_id": self.product_a.id, "product_qty": qty, "price_unit": price})
                    ],
                }
            )
        )

    def test_small_po_confirms_directly(self):
        po = self._po(500)
        po.button_confirm()
        self.assertEqual(po.state, "purchase")
        self.assertFalse(po.athera_approval_ids)

    def test_po_waits_for_levels(self):
        po = self._po(6000)
        po.button_confirm()
        self.assertEqual(po.state, "to approve", "a purchase manager is held too")
        request = po.sudo().athera_approval_ids
        self.assertEqual(request.state, "pending")
        self.assertEqual(request.amount, po.amount_total)
        self.assertEqual(set(request.approver_ids.user_id.mapped("login")), {"apo_lead", "apo_director"})
        po.with_user(self.buyer).button_approve()
        self.assertEqual(po.state, "to approve", "CE Approve does nothing before the request is approved")
        request.with_user(self.lead).action_approve()
        self.assertEqual(po.state, "to approve")
        request.with_user(self.director).action_approve()
        self.assertEqual(po.state, "purchase")
        self.assertEqual(po.athera_approval_count, 1)
        self.assertEqual(request.purchase_count, 1)

    def test_refused_po_stays(self):
        po = self._po(2000)
        po.button_confirm()
        request = po.sudo().athera_approval_ids
        self.assertEqual(set(request.approver_ids.user_id.mapped("login")), {"apo_lead"})
        request.with_user(self.lead)._refuse("Budget")
        self.assertEqual(po.state, "to approve")
        self.assertIn("Budget", po.message_ids[0].body)

    def test_edit_needs_new_approval(self):
        po = self._po(2000)
        po.button_confirm()
        first = po.sudo().athera_approval_ids
        po.button_cancel()
        po.button_draft()
        self.assertEqual(first.state, "cancel")
        po.button_confirm()
        self.assertEqual(len(po.sudo().athera_approval_ids), 2)
        self.assertEqual(po.state, "to approve")

    def test_ce_two_step_without_type(self):
        self.po_type.active = False
        self.company.write({"po_double_validation": "two_step", "po_double_validation_amount": 1000})
        user = new_test_user(self.env, "apo_user", groups="purchase.group_purchase_user", company_id=self.company.id)
        po = (
            self.env["purchase.order"]
            .with_user(user)
            .create(
                {
                    "partner_id": self.vendor_a.id,
                    "order_line": [
                        Command.create({"product_id": self.product_a.id, "product_qty": 1, "price_unit": 2000})
                    ],
                }
            )
        )
        po.button_confirm()
        self.assertEqual(po.state, "to approve")
        self.assertFalse(po.athera_approval_ids)

    def test_purchase_request_creates_rfqs(self):
        pr_type = self.env["athera.approval.category"].create(
            {
                "name": "PR Test",
                "code": "PRT",
                "kind": "purchase_request",
                "has_product": "required",
                "approver_ids": [Command.create({"user_id": self.lead.id})],
            }
        )
        request = self.env["athera.approval.request"].create(
            {
                "subject": "Office supplies",
                "category_id": pr_type.id,
                "product_line_ids": [
                    Command.create({"product_id": self.product_a.id, "quantity": 10}),
                    Command.create({"product_id": self.product_b.id, "quantity": 2}),
                    Command.create({"product_id": self.product_c.id, "quantity": 1}),
                ],
            }
        )
        request.action_submit()
        request.with_user(self.lead).action_approve()
        with self.assertRaisesRegex(UserError, "Chair"):
            request.action_create_rfq()
        request.partner_id = self.vendor_b
        request.action_create_rfq()
        self.assertEqual(len(request.rfq_ids), 2)
        rfq_b = request.rfq_ids.filtered(lambda o: o.partner_id == self.vendor_b)
        self.assertEqual(set(rfq_b.order_line.product_id.mapped("name")), {"Toner", "Chair"})
        self.assertEqual(rfq_b.origin, request.name)
        self.assertEqual(rfq_b.athera_approval_count, 1)
        self.assertEqual(request.purchase_count, 2)
        with self.assertRaisesRegex(UserError, "already"):
            request.action_create_rfq()

    def test_views(self):
        self.env["purchase.order"].with_user(self.buyer).get_views([(False, "form")])
        self.env["athera.approval.request"].with_user(self.buyer).get_views([(False, "form")])
        self.assertFalse(self.env.ref("athera_approvals_purchase.category_purchase_order").active)
