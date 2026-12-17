{
    "name": "Athera Insight SSO",
    "summary": "Menu that signs the user into Athera Insight (HMAC token, POST form, 60 s, one use)",
    "version": "20.0.1.1.0",
    "category": "Hidden",
    "author": "PT Athera Digital Solution",
    "website": "https://athera-digital.com",
    "license": "Other proprietary",
    "depends": ["web"],
    "data": [
        "security/athera_insight_security.xml",
        "data/ir_config_parameter.xml",
        "views/athera_insight_menu.xml",
    ],
    "installable": True,
}
