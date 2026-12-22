{
    "name": "Athera Chatter Bottom",
    "summary": "Show the chatter below the form on every screen size, so the form gets the full width",
    "description": "On wide screens Odoo Community 20 puts the chatter (messages, notes, activities) in a column "
    "to the right of the form, which leaves the form itself narrow. This module always puts the chatter below "
    "the form, as Odoo already does on smaller screens, in every app. The attachment preview on the side "
    "(e.g. vendor bills) keeps working. No settings: install to enable, uninstall to go back.",
    "version": "20.0.1.0.0",
    "category": "Productivity/Discuss",
    "author": "PT Athera Digital Solution",
    "website": "https://athera-digital.com",
    "license": "Other proprietary",
    "depends": ["mail"],
    "assets": {
        "web.assets_backend": [
            "athera_chatter_bottom/static/src/form_renderer_patch.js",
            "athera_chatter_bottom/static/src/form_renderer.scss",
        ],
    },
    "images": ["static/description/icon.png"],
    "installable": True,
}
