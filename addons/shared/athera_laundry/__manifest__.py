{
    "name": "Athera Laundry",
    "summary": "Laundry orders on sale orders: ticket, stages, promised date per service level, labels,"
    " WhatsApp click-to-chat, unclaimed list, consumable cost per kg",
    "version": "20.0.1.0.0",
    "category": "Sales/Sales",
    "author": "PT Athera Digital Solution",
    "website": "https://athera-digital.com",
    "license": "Other proprietary",
    "depends": ["sale_management", "pos_sale", "stock_account"],
    "data": [
        "security/ir.access.csv",
        "data/athera_laundry_data.xml",
        "report/athera_laundry_reports.xml",
        "views/athera_laundry_views.xml",
    ],
    "installable": True,
}
