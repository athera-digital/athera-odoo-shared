{
    "name": "Athera Hotel",
    "summary": "Small hotels, guest houses, villas: reservations, check-in/out, folio, housekeeping, night audit",
    "description": "A separate Hotel app for properties up to about 60 rooms (one property per company): room types as "
    "service products priced by pricelist, rooms with housekeeping status and out-of-order blocks, reservations on the "
    "sales order (the folio) with availability per night and no double booking of a room, check-in with guest "
    "registration, night audit posting each night once (no-show fee), check-out with final invoice and payment or city "
    "ledger, housekeeping board, occupancy / ADR / RevPAR, the foreign-guest list for the Imigrasi APOA report and "
    "PBJT jasa perhotelan through the Athera FnB PBJT tax and recap.",
    "version": "20.0.1.0.0",
    "category": "Sales/Hotel",
    "author": "PT Athera Digital Solution",
    "website": "https://athera-digital.com",
    "license": "Other proprietary",
    "depends": ["sale_management", "athera_fnb"],
    "external_dependencies": {"python": ["xlsxwriter"]},
    "data": [
        "security/groups.xml",
        "security/ir.access.csv",
        "report/hotel_reports.xml",
        "data/hotel_data.xml",
        "wizard/checkin_views.xml",
        "wizard/checkout_views.xml",
        "wizard/night_audit_views.xml",
        "views/product_views.xml",
        "views/room_views.xml",
        "views/stay_views.xml",
        "views/sale_order_views.xml",
        "views/audit_views.xml",
        "views/night_views.xml",
        "views/overview_views.xml",
        "views/res_partner_views.xml",
        "views/res_config_settings_views.xml",
        "views/menus.xml",
    ],
    "images": ["static/description/icon.png"],
    "application": True,
    "installable": True,
}
