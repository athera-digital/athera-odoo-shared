{
    "name": "Athera Budget",
    "summary": "Budgets per GL account and analytic account, budget vs actual per month, revisions",
    "description": "A separate Budget app: budgets for a period with lines per GL account and/or analytic account, "
    "a monthly split wizard, actuals from posted journal items and analytic lines, theoretical amount, "
    "variance and overspent lines, revisions, pivot and graph analysis and an overview per company.",
    "version": "20.0.1.0.0",
    "category": "Accounting/Accounting",
    "author": "PT Athera Digital Solution",
    "website": "https://athera-digital.com",
    "license": "Other proprietary",
    "depends": ["account"],
    "data": [
        "security/groups.xml",
        "security/ir.access.csv",
        "data/budget_data.xml",
        "views/budget_line_views.xml",
        "views/budget_views.xml",
        "views/analytic_account_views.xml",
        "views/wizard_views.xml",
        "views/overview_views.xml",
        "views/menus.xml",
    ],
    "images": ["static/description/icon.png"],
    "application": True,
    "installable": True,
}
