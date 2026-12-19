{
    "name": "Athera Helpdesk",
    "summary": "Support tickets per team with SLA in working hours, e-mail alias, customer portal and ratings",
    "description": "A separate Helpdesk app: teams with an e-mail alias, stages, tickets with priority and tags, "
    "SLA policies in working hours (first response or reaching a stage, excluded stages, public holidays from the "
    "working calendar), balanced assignment, customer portal (see, create, reply, close), ratings on closing, "
    "automatic closing of inactive tickets, an overview and reports.",
    "version": "20.0.1.0.0",
    "category": "Services/Helpdesk",
    "author": "PT Athera Digital Solution",
    "website": "https://athera-digital.com",
    "license": "Other proprietary",
    "depends": ["mail", "portal", "rating", "resource"],
    "data": [
        "security/groups.xml",
        "security/ir.access.csv",
        "data/mail_template_data.xml",
        "data/helpdesk_data.xml",
        "views/ticket_views.xml",
        "views/team_views.xml",
        "views/config_views.xml",
        "views/sla_views.xml",
        "views/overview_views.xml",
        "views/res_partner_views.xml",
        "views/portal_templates.xml",
        "views/menus.xml",
    ],
    "images": ["static/description/icon.png"],
    "application": True,
    "installable": True,
}
