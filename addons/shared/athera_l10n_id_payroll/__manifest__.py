{
    "name": "Athera Indonesia Payroll",
    "summary": "Indonesian payroll: PPh 21 TER + December recalculation, BPJS, THR, overtime, Coretax withholding list",
    "description": "Indonesian rules for Athera Payroll: PTKP status, PPh 21 with the TER rate every month and "
    "the Pasal 17 recalculation in December or the last month of employment, gross and gross-up methods, PPh 21 "
    "borne by the government (DTP) while the regulation is in force, BPJS Ketenagakerjaan (JHT, JKK, JKM, JP) and "
    "BPJS Kesehatan with the wage caps, holiday allowance (THR) wizard, overtime per PP 35/2021, daily-paid "
    "workers, the withholding list for Coretax and Indonesian accounts. Every rate, cap and table is dated data.",
    "version": "20.0.1.0.0",
    "category": "Human Resources/Payroll",
    "author": "PT Athera Digital Solution",
    "website": "https://athera-digital.com",
    "license": "Other proprietary",
    "depends": ["athera_payroll", "l10n_id"],
    "data": [
        "security/ir.access.csv",
        "data/rate_data.xml",
        "data/component_data.xml",
        "views/rate_views.xml",
        "views/hr_views.xml",
        "views/payslip_views.xml",
        "views/res_config_settings_views.xml",
        "wizard/thr_wizard_views.xml",
        "views/menus.xml",
    ],
    "post_init_hook": "post_init_hook",
    "images": ["static/description/icon.png"],
    "installable": True,
}
