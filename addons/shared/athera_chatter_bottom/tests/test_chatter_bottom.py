from odoo.tests import TransactionCase, tagged

FILES = (
    "athera_chatter_bottom/static/src/form_renderer_patch.js",
    "athera_chatter_bottom/static/src/form_renderer.scss",
)


@tagged("post_install", "-at_install")
class TestChatterBottom(TransactionCase):
    def test_backend_bundle_loads_the_patch_after_mail(self):
        bundle = self.env["ir.qweb"]._get_asset_bundle("web.assets_backend", js=True, css=True)
        urls = [f["url"] for f in bundle.files]
        mail_renderer = urls.index("/mail/static/src/chatter/web/form_renderer.js")
        for path in FILES:
            self.assertIn(f"/{path}", urls)
        self.assertGreater(urls.index(f"/{FILES[0]}"), mail_renderer)

    def test_backend_bundle_compiles(self):
        bundle = self.env["ir.qweb"]._get_asset_bundle("web.assets_backend", js=True, css=True)
        self.assertIn("athera_chatter_bottom", bundle.css().raw.decode())
