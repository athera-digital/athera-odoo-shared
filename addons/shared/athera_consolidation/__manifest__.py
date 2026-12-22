{
    "name": "Athera Consolidation",
    "summary": "Consolidated trial balance, profit and loss and balance sheet for a group of companies",
    "description": "Consolidation groups of a parent and its wholly owned subsidiaries in one database: consolidated "
    "trial balance, profit and loss and balance sheet from posted journal items (worksheet only, nothing posted), "
    "investment against subsidiary capital elimination, inter-company elimination by company partner with a "
    "reconciliation report, manual consolidation adjustments, screen, PDF, XLSX and JSON-2 API.",
    "version": "20.0.1.0.0",
    "category": "Accounting/Accounting",
    "author": "PT Athera Digital Solution",
    "website": "https://athera-digital.com",
    "license": "Other proprietary",
    "depends": ["athera_l10n_id_reports"],
    "data": [
        "security/groups.xml",
        "security/ir.access.csv",
        "data/account_tag.xml",
        "report/consolidation_report_templates.xml",
        "views/consolidation_group_views.xml",
        "views/consolidation_adjustment_views.xml",
        "views/consolidation_report_wizard_views.xml",
        "views/menus.xml",
    ],
    "images": ["static/description/icon.png"],
    "installable": True,
}
