# Menus this module re-parents under its own root, with their original parent.
MOVED_MENUS = {
    "athera_bank_statement_import.menu_athera_bank_statement_import": "account.account_transactions_menu",
    "athera_bank_reconcile.menu_athera_bank_reconcile": "account.account_transactions_menu",
}
# CE menus archived while this app is installed (payments now live in Finance).
ARCHIVED_MENUS = (
    "account.menu_action_account_payments_receivable",
    "account.menu_action_account_payments_payable",
)


def uninstall_hook(env):
    """Give the moved menus back and restore the archived ones before our root menu is deleted."""
    for menu_xmlid, parent_xmlid in MOVED_MENUS.items():
        menu = env.ref(menu_xmlid, raise_if_not_found=False)
        parent = env.ref(parent_xmlid, raise_if_not_found=False)
        if menu and parent:
            menu.parent_id = parent
    for menu_xmlid in ARCHIVED_MENUS:
        menu = env.ref(menu_xmlid, raise_if_not_found=False)
        if menu:
            menu.active = True
