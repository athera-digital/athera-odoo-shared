from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import new_test_user, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged("post_install", "-at_install")
class TestAtheraApprovalsAccount(AccountTestInvoicingCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.write({"group_ids": [(4, cls.env.ref("athera_approvals.group_manager").id)]})
        cls.cfo = new_test_user(cls.env, "apay_cfo", groups="base.group_user", company_id=cls.env.company.id)
        cls.accountant = new_test_user(
            cls.env, "apay_acc", groups="account.group_account_manager", company_id=cls.env.company.id
        )
        cls.bank = cls.company_data["default_journal_bank"]
        cls.pay_type = cls.env["athera.approval.category"].create(
            {
                "name": "Payment Test",
                "code": "PAYT",
                "kind": "payment",
                "has_amount": "required",
                "trigger_amount": 1000,
                "approver_ids": [Command.create({"user_id": cls.cfo.id, "required": True})],
            }
        )

    def _payment(self, amount, payment_type="outbound", journal=None):
        return (
            self.env["account.payment"]
            .with_user(self.accountant)
            .create(
                {
                    "payment_type": payment_type,
                    "partner_type": "supplier" if payment_type == "outbound" else "customer",
                    "partner_id": self.partner_a.id,
                    "amount": amount,
                    "journal_id": (journal or self.bank).id,
                }
            )
        )

    def test_small_and_inbound_not_gated(self):
        small = self._payment(500)
        self.assertEqual(small.athera_approval_state, "none")
        small.action_post()
        inbound = self._payment(5000, "inbound")
        self.assertEqual(inbound.athera_approval_state, "none")
        inbound.action_post()

    def test_gate(self):
        payment = self._payment(5000)
        self.assertEqual(payment.athera_approval_state, "to_request")
        with self.assertRaisesRegex(UserError, "approved request"):
            payment.action_post()
        payment.action_athera_request_approval()
        request = payment.sudo().athera_approval_ids
        self.assertEqual(payment.athera_approval_state, "pending")
        self.assertEqual(request.amount, 5000)
        with self.assertRaises(UserError):
            payment.action_post()
        request.with_user(self.cfo).action_approve()
        self.assertEqual(payment.athera_approval_state, "approved")
        payment.action_post()
        self.assertNotEqual(payment.state, "draft")
        self.assertEqual(payment.athera_approval_count, 1)
        self.assertEqual(request.action_open_payment()["res_id"], payment.id)

    def test_changed_amount_needs_new_request(self):
        payment = self._payment(5000)
        payment.action_athera_request_approval()
        payment.sudo().athera_approval_ids.with_user(self.cfo).action_approve()
        payment.amount = 7000
        self.assertEqual(payment.athera_approval_state, "to_request")
        with self.assertRaises(UserError):
            payment.action_post()

    def test_refused_then_request_again(self):
        payment = self._payment(5000)
        payment.action_athera_request_approval()
        payment.sudo().athera_approval_ids.with_user(self.cfo)._refuse("Not this month")
        self.assertEqual(payment.athera_approval_state, "refused")
        payment.action_athera_request_approval()
        self.assertEqual(len(payment.sudo().athera_approval_ids), 2)
        self.assertEqual(payment.athera_approval_state, "pending")

    def test_journal_filter(self):
        cash = self.company_data["default_journal_cash"]
        self.pay_type.journal_ids = cash
        self.assertEqual(self._payment(5000).athera_approval_state, "none")
        self.assertEqual(self._payment(5000, journal=cash).athera_approval_state, "to_request")

    def test_views(self):
        self.env["account.payment"].with_user(self.accountant).get_views([(False, "form")])
        self.env["athera.approval.category"].with_user(self.accountant).get_views([(False, "form")])
        self.assertFalse(self.env.ref("athera_approvals_account.category_payment").active)
