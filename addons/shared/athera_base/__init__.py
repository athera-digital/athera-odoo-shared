def post_init_hook(env):
    """Indonesian defaults for the main company and the admin user (fresh databases)."""
    company = env.ref("base.main_company")
    idr = env.ref("base.IDR")
    idr.active = True
    values = {"country_id": env.ref("base.id").id}
    # The currency can only change before any journal item exists.
    lines = env.get("account.move.line")
    if lines is None or not lines.search_count([("company_id", "=", company.id)], limit=1):
        values["currency_id"] = idr.id
    company.write(values)
    env.ref("base.user_admin").tz = "Asia/Jakarta"
