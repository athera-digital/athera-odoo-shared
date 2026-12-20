from odoo import http
from odoo.exceptions import AccessError, MissingError
from odoo.http import request

from odoo.addons.sale.controllers import portal


class AtheraRecurringPortal(portal.CustomerPortal):
    @http.route(["/my/orders/<int:order_id>/athera_close"], type="http", auth="user", methods=["POST"], website=True)
    def portal_athera_close(self, order_id, access_token=None, reason_id=None, **kw):
        try:
            order = self._document_check_access("sale.order", order_id, access_token=access_token)
        except (AccessError, MissingError):
            return request.redirect("/my")
        if not order._athera_portal_can_close():
            return request.redirect(order.get_portal_url())
        reason = request.env["athera.recurring.close.reason"].sudo().browse(int(reason_id or 0)).exists()
        if not reason or not reason.portal_visible or not reason.active:
            return request.redirect(order.get_portal_url())
        order._athera_close(order._athera_portal_close_date(), reason)
        return request.redirect(order.get_portal_url())
