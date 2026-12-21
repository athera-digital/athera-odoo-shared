{
    "name": "Athera Rental - Fleet",
    "summary": "Rent out cars and motorbikes: vehicle link, documents, odometer and fuel, drivers",
    "description": "Glue between Athera Rental and Fleet: a rental serial is linked to a fleet vehicle; vehicles in "
    "service, written off or with an expired STNK / KIR are not available; pick-up and return record odometer and fuel "
    "level, extra km and fuel fees are added on return; rentals with a driver add the driver fee, refuse double-booked "
    "drivers and charge driver overtime.",
    "version": "20.0.1.0.0",
    "category": "Sales/Rental",
    "author": "PT Athera Digital Solution",
    "website": "https://athera-digital.com",
    "license": "Other proprietary",
    "depends": ["athera_rental", "fleet", "hr"],
    "data": [
        "security/groups.xml",
        "security/ir.access.csv",
        "data/fleet_data.xml",
        "report/rental_reports.xml",
        "wizard/rental_wizard_views.xml",
        "wizard/unit_wizard_views.xml",
        "views/fleet_vehicle_views.xml",
        "views/product_views.xml",
        "views/sale_order_views.xml",
        "views/hr_employee_views.xml",
        "views/overview_views.xml",
        "views/res_config_settings_views.xml",
        "views/menus.xml",
    ],
    "images": ["static/description/icon.png"],
    "auto_install": ["athera_rental", "fleet"],
    "installable": True,
}
