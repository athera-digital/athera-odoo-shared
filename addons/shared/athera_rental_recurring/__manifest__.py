{
    "name": "Athera Rental - Monthly Contracts",
    "summary": "Long rentals billed every period: the unit stays blocked for the whole contract",
    "description": "Glue between Athera Rental and Athera Subscriptions: a rental order with a plan is a rental "
    "contract. "
    "The unit is blocked from the start date to the end of the term, each period is invoiced by the subscription "
    "engine (the deposit with the first invoice), renewals and early closes move the return date, and a unit can be "
    "swapped for another one of the same product during the contract.",
    "version": "20.0.1.0.0",
    "category": "Sales/Rental",
    "author": "PT Athera Digital Solution",
    "website": "https://athera-digital.com",
    "license": "Other proprietary",
    "depends": ["athera_rental", "athera_sale_recurring"],
    "data": [
        "security/ir.access.csv",
        "wizard/swap_wizard_views.xml",
        "views/sale_order_views.xml",
    ],
    "images": ["static/description/icon.png"],
    "auto_install": True,
    "installable": True,
}
