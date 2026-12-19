{
    "name": "Athera Deferred Revenue and Expense",
    "summary": "Deferred revenue and prepaid expense from invoice and bill lines, recognised monthly",
    "description": "Set a start and end date on an invoice or bill line: when the document is posted the amount moves "
    "to a deferred revenue or prepaid expense account and is recognised month by month (by months or by days), "
    "with a schedule per line, a daily recognition job and a block on the Accounting overview.",
    "version": "20.0.1.0.0",
    "category": "Accounting/Accounting",
    "author": "PT Athera Digital Solution",
    "website": "https://athera-digital.com",
    "license": "Other proprietary",
    "depends": ["athera_accounting"],
    "data": [
        "security/ir.access.csv",
        "data/deferral_data.xml",
        "views/deferral_views.xml",
        "views/deferral_line_views.xml",
        "views/account_move_views.xml",
        "views/res_config_settings_views.xml",
        "views/overview_views.xml",
        "views/menus.xml",
    ],
    "images": ["static/description/icon.png"],
    "post_init_hook": "post_init_hook",
    "installable": True,
}
