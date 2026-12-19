def post_init_hook(env):
    env["res.company"].search([])._athera_deferred_fill_defaults()
