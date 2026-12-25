{
    "name": "Athera Plantation",
    "summary": "Estates and smallholders: blocks, harvest sheets, piece-rate, weighbridge, plasma farmers, mill "
    "delivery, TBM",
    "description": "A separate Plantation app for oil palm, rubber and coffee estates and smallholder groups (one"
    " estate per company): afdeling and blocks with their own analytic account, daily harvest sheets per mandor "
    "posting the crop to stock, field work orders issuing fertiliser and chemicals to a block, piece-rate"
    " pay (basis, premium, penalties), weighbridge tickets for crop bought from plasma and independent "
    "farmers at the price of the period and for trips to the mill invoiced on the mill net weight, farmer"
    " advances deducted from their bills, optional PPh 22 for collectors, immature plantation (TBM) cost "
    "capitalised and turned into a bearer-plant asset when the block matures, and production, "
    "productivity and cost reports.",
    "version": "20.0.1.0.1",
    "category": "Inventory/Plantation",
    "author": "PT Athera Digital Solution",
    "website": "https://athera-digital.com",
    "license": "Other proprietary",
    "depends": ["stock_account", "purchase_stock", "sale_stock", "sale_management", "hr", "athera_asset"],
    "data": [
        "security/groups.xml",
        "security/ir.access.csv",
        "data/plantation_data.xml",
        "views/estate_views.xml",
        "views/harvest_views.xml",
        "views/work_views.xml",
        "views/ticket_views.xml",
        "views/advance_views.xml",
        "views/purchase_sale_views.xml",
        "views/overview_views.xml",
        "views/res_config_settings_views.xml",
        "views/menus.xml",
    ],
    "images": ["static/description/icon.png"],
    "application": True,
    "installable": True,
}
