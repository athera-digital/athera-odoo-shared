{
    "name": "Athera Finance Reports",
    "summary": "Aged receivable and payable, partner ledger for the Athera Finance app",
    "description": "Aged receivable/payable by due-date bucket (list, pivot, graph) and a partner ledger with opening "
    "balance, debit, credit and closing balance per partner for a period.",
    "version": "20.0.1.0.0",
    "category": "Accounting/Accounting",
    "author": "PT Athera Digital Solution",
    "website": "https://athera-digital.com",
    "license": "Other proprietary",
    "depends": ["athera_finance"],
    "data": [
        "security/ir.access.csv",
        "views/aged_views.xml",
        "views/partner_ledger_views.xml",
        "views/menus.xml",
    ],
    "images": ["static/description/icon.png"],
    "installable": True,
}
