{
    "name": "Athera Analytics SSO",
    "summary": "Menu SSO to Athera Analytics, Odoo login check and GL/TB pull for Analytics (signed requests)",
    "version": "20.0.1.0.0",
    "category": "Hidden",
    "author": "PT Athera Digital Solution",
    "website": "https://athera-digital.com",
    "license": "Other proprietary",
    "depends": ["web"],
    "data": [
        "security/athera_analytics_security.xml",
        "data/ir_config_parameter.xml",
        "views/athera_analytics_menu.xml",
    ],
    "installable": True,
}
