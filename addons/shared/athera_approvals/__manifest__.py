{
    "name": "Athera Approvals",
    "summary": "Approval requests with approvers per type, levels by amount, minimum approvals and an overview",
    "description": "A separate Approvals app: approval types with their own fields (contact, date, period, amount, "
    "quantity, reference, location, products, documents), approvers per level with a minimum amount, required "
    "approvers and minimum approvals, level-by-level or free-order approval, activities for each approver, refuse "
    "with a reason, withdraw, force approval by managers, and an overview. Purchase-order, payment and "
    "employee-manager rules come with small add-on modules.",
    "version": "20.0.1.0.1",
    "category": "Productivity/Approvals",
    "author": "PT Athera Digital Solution",
    "website": "https://athera-digital.com",
    "license": "Other proprietary",
    "depends": ["mail", "product"],
    "data": [
        "security/groups.xml",
        "security/ir.access.csv",
        "data/approval_data.xml",
        "views/request_views.xml",
        "views/category_views.xml",
        "views/wizard_views.xml",
        "views/overview_views.xml",
        "views/menus.xml",
    ],
    "images": ["static/description/icon.png"],
    "application": True,
    "installable": True,
}
