from odoo import Command
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestAtheraApprovalsHr(TransactionCase):
    def test_manager_added_as_level_one(self):
        company = self.env.company
        boss = new_test_user(self.env, "ahr_boss", groups="base.group_user", company_id=company.id)
        staff = new_test_user(self.env, "ahr_staff", groups="base.group_user", company_id=company.id)
        finance = new_test_user(self.env, "ahr_finance", groups="base.group_user", company_id=company.id)
        boss_emp = self.env["hr.employee"].create({"name": "Boss", "user_id": boss.id})
        self.env["hr.employee"].create({"name": "Staff", "user_id": staff.id, "parent_id": boss_emp.id})
        category = self.env["athera.approval.category"].create(
            {
                "name": "Leave Money",
                "code": "LM",
                "manager_approval": True,
                "approver_ids": [Command.create({"user_id": finance.id, "level": 2, "required": True})],
            }
        )
        request = (
            self.env["athera.approval.request"]
            .with_user(staff)
            .create({"subject": "Advance", "category_id": category.id})
        )
        request.action_submit()
        lines = {a.user_id.login: (a.level, a.required, a.status) for a in request.sudo().approver_ids}
        self.assertEqual(lines, {"ahr_boss": (1, True, "pending"), "ahr_finance": (2, True, "new")})
        request.with_user(boss).action_approve()
        request.with_user(finance).action_approve()
        self.assertEqual(request.state, "approved")
        # The manager asking for themselves is not added twice.
        own = self.env["athera.approval.request"].with_user(boss).create({"subject": "Own", "category_id": category.id})
        own.action_submit()
        self.assertEqual(own.sudo().approver_ids.user_id.mapped("login"), ["ahr_finance"])
        self.env["athera.approval.category"].get_views([(False, "form")])
