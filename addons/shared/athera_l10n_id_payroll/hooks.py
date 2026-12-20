def post_init_hook(env):
    """Indonesian accounts on the payroll components for every company with the Indonesian chart."""
    for company in env["res.company"].search([("chart_template", "=", "id")]):
        company._athera_id_payroll_setup()
