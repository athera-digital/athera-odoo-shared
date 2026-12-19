from odoo.tests import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestCfo(TransactionCase):
    def test_cfo_has_both_managers(self):
        user = new_test_user(self.env, "cfo_user", groups="athera_finance_accounting.group_cfo")
        for group in (
            "athera_finance.group_manager",
            "athera_accounting.group_manager",
            "account.group_account_manager",
        ):
            self.assertTrue(user.has_group(group), group)
        menus = self.env["ir.ui.menu"].with_user(user)._visible_menu_ids()
        for root in ("athera_finance.menu_root", "athera_accounting.menu_root"):
            self.assertIn(self.env.ref(root).id, menus, root)
