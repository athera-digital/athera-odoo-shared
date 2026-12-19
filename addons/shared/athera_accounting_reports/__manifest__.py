{
    "name": "Athera Accounting Reports",
    "summary": "Cash-flow statement and tax summary (PPN) for the Athera Accounting app",
    "description": "Cash-flow statement (direct method: operating, investing, financing, unreconciled) that ties "
    "opening and closing cash, and a tax summary of output and input tax per tax and month (list, pivot, graph).",
    "version": "20.0.1.0.0",
    "category": "Accounting/Accounting",
    "author": "PT Athera Digital Solution",
    "website": "https://athera-digital.com",
    "license": "Other proprietary",
    "depends": ["athera_accounting"],
    "data": [
        "security/ir.access.csv",
        "views/cash_flow_views.xml",
        "views/tax_summary_views.xml",
        "views/menus.xml",
    ],
    "images": ["static/description/icon.png"],
    "installable": True,
}
