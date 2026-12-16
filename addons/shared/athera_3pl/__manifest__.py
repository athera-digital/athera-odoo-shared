{
    "name": "Athera 3PL",
    "summary": "3PL warehousing: storage and handling contracts, monthly billing, stock statement per owner,"
    " PPN besaran tertentu (code 05)",
    "version": "20.0.1.1.0",
    "category": "Inventory/Inventory",
    "author": "PT Athera Digital Solution",
    "website": "https://athera-digital.com",
    "license": "Other proprietary",
    "depends": ["stock", "account", "l10n_id_efaktur_coretax"],
    "data": [
        "security/ir.access.csv",
        "data/athera_3pl_cron.xml",
        "report/athera_3pl_templates.xml",
        "views/athera_3pl_views.xml",
    ],
    "installable": True,
}
