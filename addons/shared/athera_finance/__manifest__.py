{
    "name": "Athera Finance",
    "summary": "Separate Finance app for Odoo Community: bank and cash, payments, transfers, reconciliation, overview",
    "description": "Moves payments, bank statement import and bank reconciliation out of Invoicing into a Finance app "
    "with its own groups, adds internal transfers between bank and cash journals and a finance overview.",
    "version": "20.0.1.0.0",
    "category": "Accounting/Accounting",
    "author": "PT Athera Digital Solution",
    "website": "https://athera-digital.com",
    "license": "Other proprietary",
    "depends": ["account", "athera_bank_statement_import", "athera_bank_reconcile"],
    "data": [
        "security/groups.xml",
        "security/ir.access.csv",
        "views/overview_views.xml",
        "views/transfer_wizard_views.xml",
        "views/account_views.xml",
        "views/menus.xml",
    ],
    "images": ["static/description/icon.png"],
    "uninstall_hook": "uninstall_hook",
    "application": True,
    "installable": True,
}
