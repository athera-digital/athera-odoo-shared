{
    "name": "Athera Import Mutasi Bank",
    "summary": "Import bank statements (MT940, CSV, XLSX) into Odoo Community, duplicates refused",
    "version": "20.0.1.0.0",
    "category": "Accounting/Accounting",
    "author": "PT Athera Digital Solution",
    "website": "https://athera-digital.com",
    "license": "Other proprietary",
    "depends": ["account"],
    "data": [
        "security/ir.access.csv",
        "views/account_journal_views.xml",
        "views/bank_statement_import_wizard_views.xml",
    ],
    "installable": True,
}
