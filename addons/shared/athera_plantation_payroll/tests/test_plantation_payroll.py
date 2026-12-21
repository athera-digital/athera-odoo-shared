from datetime import date

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.athera_payroll.tests.test_payroll import PayrollCase


@tagged("post_install", "-at_install")
class TestPlantationPayroll(PayrollCase):
    def test_piece_rate_on_payslip(self):
        for xmlid in ("component_piece_wage", "component_piece_premium"):
            self.env.ref(f"athera_plantation_payroll.{xmlid}").debit_account_id = self.acc_salary
        palm = self.env.ref("athera_plantation.crop_oil_palm")
        afd = self.env["athera.plantation.afdeling"].create({"code": "AFD9", "name": "Afdeling IX"})
        block = self.env["athera.plantation.block"].create(
            {"code": "Z01", "afdeling_id": afd.id, "crop_id": palm.id, "area": 10, "state": "tm"}
        )
        self.env["athera.plantation.rate"].create(
            {
                "crop_id": palm.id,
                "work_type": "harvest",
                "unit": "kg",
                "basis": 1000,
                "daily_wage": 100000,
                "rate": 50,
                "penalty_unripe": 5000,
            }
        )
        mandor = self.env["hr.employee"].create({"name": "Mandor Payroll"})
        sheet = self.env["athera.plantation.harvest"].create(
            {
                "mandor_id": mandor.id,
                "date": date(2026, 12, 2),
                "line_ids": [
                    Command.create({"employee_id": self.ani.id, "block_id": block.id, "kg": 1400, "unripe": 1})
                ],
            }
        )
        sheet.action_confirm()
        run = self._run()
        run.action_generate()
        run.action_compute()
        slip = run.slip_ids.filtered(lambda s: s.employee_id == self.ani)
        self.assertEqual(self._line(slip, "PLT_WAGE"), 100000)
        self.assertEqual(self._line(slip, "PLT_PREMIUM"), 400 * 50 - 5000)
        run.action_compute()
        self.assertEqual(len(slip.input_ids), 2)  # rerun replaces, never doubles
        self.assertEqual(self._line(slip, "PLT_PREMIUM"), 15000)
        budi = run.slip_ids.filtered(lambda s: s.employee_id == self.budi)
        self.assertFalse(budi.input_ids)
        run.action_confirm()
        with self.assertRaises(UserError):
            sheet.action_cancel()
