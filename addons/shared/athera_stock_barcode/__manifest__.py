{
    "name": "Athera Barcode",
    "summary": "Scan receipts, deliveries, transfers, batches and stock counts with a scanner or a phone camera",
    "description": "A separate Barcode app: a mobile-first scanning screen on top of Inventory transfers, batch "
    "transfers and stock counts. Works with keyboard-wedge scanners and the phone camera, reads the Default and GS1 "
    "nomenclatures (product, packaging, lot/serial, quantity, expiry, location, package), scan rules per operation "
    "type, command barcodes, put in pack, backorders, and a report of transfers validated by scan.",
    "version": "20.0.1.0.0",
    "category": "Supply Chain/Inventory",
    "author": "PT Athera Digital Solution",
    "website": "https://athera-digital.com",
    "license": "Other proprietary",
    "depends": ["stock", "barcodes", "barcodes_gs1_nomenclature"],
    "data": [
        "report/barcode_sheets.xml",
        "views/stock_picking_type_views.xml",
        "views/stock_picking_views.xml",
        "views/stock_quant_views.xml",
        "views/res_config_settings_views.xml",
        "views/menus.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "athera_stock_barcode/static/src/**/*",
        ],
    },
    "images": ["static/description/icon.png"],
    "application": True,
    "installable": True,
}
