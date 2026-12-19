# CE menus this module re-parents under its own root, with their CE parent.
MOVED_MENUS = {
    "account.account_transactions_menu": "account.menu_finance_entries",
    "account.account_closing_menu": "account.menu_finance_entries",
    "account.account_audit_menu": "account.menu_finance",
    "account.menu_finance_reports": "account.menu_finance",
    "account.account_account_menu": "account.menu_finance_configuration",
    "account.menu_analytic_accounting": "account.menu_finance_configuration",
}


def uninstall_hook(env):
    """Give the moved CE menus back to Invoicing before our root menu is deleted."""
    for menu_xmlid, parent_xmlid in MOVED_MENUS.items():
        menu = env.ref(menu_xmlid, raise_if_not_found=False)
        parent = env.ref(parent_xmlid, raise_if_not_found=False)
        if menu and parent:
            menu.parent_id = parent
