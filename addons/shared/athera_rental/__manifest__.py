{
    "name": "Athera Rental",
    "summary": "Rent out equipment: rental periods, prices per hour/day/week/month, availability, pick-up and return",
    "description": "A separate Rental app on the sales order: rental products with prices per hour, day, week or month "
    "(cheapest combination), preparation time, availability per product and serial number, pick-up and return "
    "wizards with internal stock moves (items stay company assets), security deposit on a liability account refunded "
    "by credit note, automatic late fees, damage fees and a damaged location, receipts, a schedule calendar, "
    "late reminders and reports.",
    "version": "20.0.1.0.0",
    "category": "Sales/Rental",
    "author": "PT Athera Digital Solution",
    "website": "https://athera-digital.com",
    "license": "Other proprietary",
    "depends": ["sale_stock", "sale_management"],
    "data": [
        "security/groups.xml",
        "security/ir.access.csv",
        "data/rental_data.xml",
        "report/rental_reports.xml",
        "wizard/rental_wizard_views.xml",
        "views/product_views.xml",
        "views/sale_order_views.xml",
        "views/schedule_views.xml",
        "views/overview_views.xml",
        "views/res_config_settings_views.xml",
        "views/stock_views.xml",
        "views/res_partner_views.xml",
        "views/portal_templates.xml",
        "views/menus.xml",
    ],
    "images": ["static/description/icon.png"],
    "application": True,
    "installable": True,
}
