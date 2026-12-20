{
    "name": "Athera Subscriptions",
    "summary": "Recurring sales on the sales order: plans, period invoices, renewals, upsells, MRR and churn",
    "description": "A separate Subscriptions app: recurring plans (weeks, months or years; prepaid or postpaid; draft, "
    "posted or posted and e-mailed invoices; minimum term; automatic or manual renewal; auto-close when unpaid), "
    "recurring prices per plan on products, subscriptions as confirmed sales orders with period invoices made by a "
    "daily job, pause and resume, closing with reasons (also by the customer in the portal), upsell and downsell with "
    "prorated invoices, and MRR, churn and retention reports.",
    "version": "20.0.1.0.0",
    "category": "Sales/Subscriptions",
    "author": "PT Athera Digital Solution",
    "website": "https://athera-digital.com",
    "license": "Other proprietary",
    "depends": ["sale_management", "account"],
    "data": [
        "security/groups.xml",
        "security/ir.access.csv",
        "data/recurring_data.xml",
        "wizard/close_wizard_views.xml",
        "views/plan_views.xml",
        "views/product_views.xml",
        "views/sale_order_views.xml",
        "views/account_move_views.xml",
        "views/report_views.xml",
        "views/overview_views.xml",
        "views/res_partner_views.xml",
        "views/portal_templates.xml",
        "views/menus.xml",
    ],
    "images": ["static/description/icon.png"],
    "application": True,
    "installable": True,
}
