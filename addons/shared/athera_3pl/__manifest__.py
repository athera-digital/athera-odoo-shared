{
    "name": "Athera 3PL",
    "summary": "3PL warehousing: storage and handling contracts, monthly billing, stock statement per owner",
    "version": "20.0.1.0.0",
    "category": "Inventory/Inventory",
    "author": "PT Athera Digital Solution",
    "website": "https://athera-digital.com",
    "license": "Other proprietary",
    "depends": ["stock", "account"],
    "data": [
        "security/ir.access.csv",
        "data/athera_3pl_cron.xml",
        "report/athera_3pl_templates.xml",
        "views/athera_3pl_views.xml",
    ],
    "installable": True,
}
