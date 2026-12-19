{
    "name": "Athera Approvals - Payments",
    "summary": "Outgoing payments from an amount need an approved request before they can be confirmed",
    "description": "Bridge between Athera Approvals and Invoicing: approval types of kind Outgoing Payment Approval "
    "(minimum amount, optional journals) block Confirm on matching outgoing payments until the approval request "
    "made from the payment is approved. Smart buttons both ways.",
    "version": "20.0.1.0.0",
    "category": "Accounting/Accounting",
    "author": "PT Athera Digital Solution",
    "website": "https://athera-digital.com",
    "license": "Other proprietary",
    "depends": ["athera_approvals", "account"],
    "data": [
        "data/approval_data.xml",
        "views/category_views.xml",
        "views/request_views.xml",
        "views/payment_views.xml",
    ],
    "images": ["static/description/icon.png"],
    "auto_install": True,
    "installable": True,
}
