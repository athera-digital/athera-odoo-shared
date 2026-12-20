{
    "name": "Athera Payroll",
    "summary": "Payroll engine: salary components, monthly payroll runs, payslips, salary journal entry and payment",
    "description": "A separate Payroll app on the CE employee contract (hr.version): salary components (contract wage, "
    "fixed amounts per employee, percentages, payslip inputs, localisation-computed lines), salary structures per "
    "structure type, monthly payroll runs per company with one payslip per employee (prorata for joiners, leavers and "
    "raises, unpaid leave deduction), one posted journal entry per run with net pay per employee on the salary "
    "payable, "
    "payment through the standard payment wizard, a transfer file, payslip PDF and e-mail, own payslips for "
    "employees, payroll register reports and an overview. Country rules come from a localisation module.",
    "version": "20.0.1.0.0",
    "category": "Human Resources/Payroll",
    "author": "PT Athera Digital Solution",
    "website": "https://athera-digital.com",
    "license": "Other proprietary",
    "depends": ["hr", "hr_work_entry", "account"],
    "data": [
        "security/groups.xml",
        "security/ir.access.csv",
        "data/payroll_data.xml",
        "report/payslip_report.xml",
        "data/mail_template.xml",
        "views/component_views.xml",
        "views/payslip_views.xml",
        "views/run_views.xml",
        "views/hr_views.xml",
        "views/overview_views.xml",
        "views/res_config_settings_views.xml",
        "views/menus.xml",
    ],
    "images": ["static/description/icon.png"],
    "application": True,
    "installable": True,
}
