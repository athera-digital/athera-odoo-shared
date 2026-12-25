{
    "name": "Athera Assets",
    "summary": "Fixed assets: depreciation board, Indonesian fiscal groups (PMK 72/2023), assets from bills, disposal",
    "description": "A separate Assets app: asset categories per Indonesian fiscal group, "
    "straight-line and declining-balance depreciation posted monthly, "
    "a fiscal depreciation schedule with the fiscal correction per year, "
    "assets created from vendor-bill lines, sale and scrapping, "
    "capitalised additions, revaluation and impairment.",
    "version": "20.0.1.0.1",
    "category": "Accounting/Accounting",
    "author": "PT Athera Digital Solution",
    "website": "https://athera-digital.com",
    "license": "Other proprietary",
    "depends": ["account"],
    "data": [
        "security/groups.xml",
        "security/ir.access.csv",
        "data/asset_data.xml",
        "views/asset_category_views.xml",
        "views/asset_views.xml",
        "views/asset_line_views.xml",
        "views/asset_fiscal_line_views.xml",
        "views/asset_change_views.xml",
        "views/account_move_views.xml",
        "views/wizard_views.xml",
        "views/overview_views.xml",
        "views/menus.xml",
    ],
    "images": ["static/description/icon.png"],
    "application": True,
    "installable": True,
}
