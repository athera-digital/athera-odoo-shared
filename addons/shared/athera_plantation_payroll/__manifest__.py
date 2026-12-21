{
    "name": "Athera Plantation - Payroll",
    "summary": "Piece-rate pay from harvest sheets and field work on the Indonesian payslip",
    "description": "Bridge between Athera Plantation and Athera Payroll: the daily wage and the premium"
    " (less penalties) of confirmed harvest sheets and finished field work orders in the payslip period become payslip "
    "inputs every time the payslip is computed, so a rerun replaces them and never counts twice. A "
    "harvest sheet already paid on a confirmed payslip cannot be cancelled.",
    "version": "20.0.1.0.0",
    "category": "Human Resources/Payroll",
    "author": "PT Athera Digital Solution",
    "website": "https://athera-digital.com",
    "license": "Other proprietary",
    "depends": ["athera_plantation", "athera_payroll"],
    "data": ["data/component_data.xml"],
    "images": ["static/description/icon.png"],
    "auto_install": True,
    "installable": True,
}
