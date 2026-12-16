{
    "name": "Athera Retail",
    "summary": "Retail shops: monthly PPN recap of POS receipts (faktur pajak digunggung) with Coretax XML",
    "version": "20.0.1.0.1",
    "category": "Accounting/Accounting",
    "author": "PT Athera Digital Solution",
    "website": "https://athera-digital.com",
    "license": "Other proprietary",
    "depends": ["point_of_sale", "l10n_id", "athera_gl_tb", "athera_l10n_id_pph_final"],
    "data": [
        "security/ir.access.csv",
        "report/retail_templates.xml",
        "views/retail_views.xml",
    ],
    "installable": True,
}
