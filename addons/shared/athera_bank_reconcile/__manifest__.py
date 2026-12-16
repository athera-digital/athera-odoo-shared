{
    "name": "Athera Rekonsiliasi Bank",
    "summary": "Match bank statement lines to open invoices, bills and payments in Odoo Community",
    "version": "20.0.1.0.0",
    "category": "Accounting/Accounting",
    "author": "PT Athera Digital Solution",
    "website": "https://athera-digital.com",
    "license": "Other proprietary",
    "depends": ["account"],
    "data": [
        "security/ir.access.csv",
        "views/bank_reconcile_wizard_views.xml",
        "views/account_bank_statement_line_views.xml",
    ],
    "installable": True,
}
