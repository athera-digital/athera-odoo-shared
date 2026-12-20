{
    "name": "Athera Hotel - Point of Sale",
    "summary": "Charge restaurant and room-service orders to the guest's room and collect them at check-out",
    "description": "Glue between Athera Hotel and Point of Sale: a Customer Account payment method marked "
    "'Charge to Room' accepts only in-house guests, links the POS order to the guest's stay, lists it on the folio and "
    "collects it at check-out. Revenue and PBJT stay in the POS session (booked once).",
    "version": "20.0.1.0.0",
    "category": "Sales/Hotel",
    "author": "PT Athera Digital Solution",
    "website": "https://athera-digital.com",
    "license": "Other proprietary",
    "depends": ["athera_hotel", "point_of_sale"],
    "data": ["views/hotel_pos_views.xml"],
    "images": ["static/description/icon.png"],
    "auto_install": True,
    "installable": True,
}
