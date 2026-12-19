{
    "name": "Athera Approvals - Purchase",
    "summary": "Purchase orders above an amount wait for an approval request; approved purchase requests create RFQs",
    "description": "Bridge between Athera Approvals and Purchase: approval types of kind Purchase Order Approval send "
    "purchase orders from a given amount to To Approve with an approval request (levels by amount); approving the "
    "request approves the order. Approval types of kind Purchase Request create one RFQ per vendor from the "
    "requested products. Smart buttons both ways.",
    "version": "20.0.1.0.0",
    "category": "Inventory/Purchase",
    "author": "PT Athera Digital Solution",
    "website": "https://athera-digital.com",
    "license": "Other proprietary",
    "depends": ["athera_approvals", "purchase"],
    "data": [
        "data/approval_data.xml",
        "views/request_views.xml",
        "views/purchase_views.xml",
    ],
    "images": ["static/description/icon.png"],
    "auto_install": True,
    "installable": True,
}
