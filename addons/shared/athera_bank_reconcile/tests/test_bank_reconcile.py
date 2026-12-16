from odoo.exceptions import AccessError
from odoo.tests import new_test_user, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged("post_install", "-at_install")
class TestBankReconcile(AccountTestInvoicingCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.journal = cls.company_data["default_journal_bank"]
        cls.expense = cls.company_data["default_account_expense"]

    def _invoice(self, move_type, amount, partner=None):
        return self.init_invoice(
            move_type,
            partner=partner or self.partner_a,
            invoice_date="2026-03-01",
            post=True,
            amounts=[amount],
            taxes=[],
        )

    def _st_line(self, amount, label="TRANSFER", partner=None):
        return self.env["account.bank.statement.line"].create(
            {
                "journal_id": self.journal.id,
                "date": "2026-03-05",
                "amount": amount,
                "payment_ref": label,
                "partner_id": partner.id if partner else False,
            }
        )

    def _open_item(self, move):
        return move.line_ids.filtered(
            lambda line: line.account_id.account_type in ("asset_receivable", "liability_payable")
        )

    def _suspense(self, st_line):
        return st_line._seek_for_lines()[1]

    def test_reference_match_first_and_reconciles(self):
        self._invoice("out_invoice", 1110000)  # same amount, other reference
        invoice = self._invoice("out_invoice", 1110000)
        st_line = self._st_line(1110000, f"TRSF E-BANKING CR {invoice.name} PT A")
        candidates = st_line._athera_candidates()
        self.assertEqual(candidates[0], (self._open_item(invoice), 150))
        self.assertEqual(candidates[1][1], 50)

        wizard = self.env["athera.bank.reconcile.wizard"]._create_for(st_line)
        wizard.candidate_ids.filtered(lambda c: c.move_id == invoice).selected = True
        self.assertEqual(wizard.remaining, 0)
        wizard.action_match()
        self.assertTrue(st_line.is_reconciled)
        self.assertFalse(self._suspense(st_line))
        self.assertEqual(invoice.payment_state, "paid")
        self.assertEqual(st_line.partner_id, self.partner_a)

    def test_auto_match_bill_by_partner_and_amount(self):
        bill = self._invoice("in_invoice", 250000)
        self._invoice("in_invoice", 250000, partner=self.partner_b)
        st_line = self._st_line(-250000, "TRSF KE PEMASOK", partner=self.partner_a)
        st_line.action_athera_auto_match()
        self.assertTrue(st_line.is_reconciled)
        self.assertEqual(bill.payment_state, "paid")

    def test_auto_match_leaves_ambiguous(self):
        bills = self._invoice("in_invoice", 300000) + self._invoice("in_invoice", 300000)
        st_line = self._st_line(-300000, "TRSF KE PEMASOK", partner=self.partner_a)
        result = st_line.action_athera_auto_match()
        self.assertFalse(st_line.is_reconciled)
        self.assertEqual(set(bills.mapped("payment_state")), {"not_paid"})
        self.assertIn("0 mutasi dicocokkan, 1", result["params"]["message"])

    def test_partial_payment_of_invoice(self):
        invoice = self._invoice("out_invoice", 1000000)
        st_line = self._st_line(600000, "CICILAN 1")
        st_line._athera_reconcile(self._open_item(invoice))
        self.assertTrue(st_line.is_reconciled)
        self.assertEqual(invoice.payment_state, "partial")
        self.assertEqual(invoice.amount_residual, 400000)

    def test_writeoff_bank_fee(self):
        st_line = self._st_line(-6500, "BIAYA ADM")
        st_line._athera_reconcile(
            self.env["account.move.line"], [{"account_id": self.expense.id, "name": "Biaya adm bank", "amount": 6500}]
        )
        self.assertTrue(st_line.is_reconciled)
        fee = st_line.move_id.line_ids.filtered(lambda line: line.account_id == self.expense)
        self.assertEqual((fee.debit, fee.credit), (6500, 0))

    def test_under_match_keeps_suspense_then_second_match(self):
        first = self._invoice("out_invoice", 700000)
        second = self._invoice("out_invoice", 300000)
        st_line = self._st_line(1000000, "SETORAN")
        st_line._athera_reconcile(self._open_item(first))
        self.assertFalse(st_line.is_reconciled)
        self.assertEqual(self._suspense(st_line).credit, 300000)
        self.assertEqual(first.payment_state, "paid")
        # the rest is offered again, the exact amount first
        candidates = st_line._athera_candidates()
        self.assertEqual(candidates[0][0], self._open_item(second))
        st_line._athera_reconcile(self._open_item(second))
        self.assertTrue(st_line.is_reconciled)
        self.assertEqual(second.payment_state, "paid")

    def test_undo_restores_suspense(self):
        invoice = self._invoice("out_invoice", 500000)
        st_line = self._st_line(500000, invoice.name)
        st_line.action_athera_auto_match()
        self.assertEqual(invoice.payment_state, "paid")
        st_line.action_athera_undo()
        self.assertFalse(st_line.is_reconciled)
        self.assertEqual(self._suspense(st_line).credit, 500000)
        self.assertEqual(invoice.payment_state, "not_paid")

    def test_access_refused_without_accounting(self):
        st_line = self._st_line(100000)
        outsider = new_test_user(self.env, login="no_accounting_reco", groups="base.group_user")
        with self.assertRaises(AccessError):
            st_line.with_user(outsider)._athera_candidates()
        with self.assertRaises(AccessError):
            self.env["athera.bank.reconcile.wizard"].with_user(outsider).create({"st_line_id": st_line.id})
