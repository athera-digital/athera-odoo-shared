from odoo import http
from odoo.exceptions import AccessError, MissingError, UserError
from odoo.http import request
from odoo.tools import plaintext2html

from odoo.addons.portal.controllers import portal
from odoo.addons.portal.controllers.portal import pager as portal_pager

TICKET = "athera.helpdesk.ticket"


class AtheraHelpdeskPortal(portal.CustomerPortal):
    def _prepare_portal_counter_values(self, counter):
        if counter == "athera_ticket_count":
            return TICKET, [], "read"
        return super()._prepare_portal_counter_values(counter)

    def _ticket_domain(self):
        return [("commercial_partner_id", "=", request.env.user.partner_id.commercial_partner_id.id)]

    def _portal_teams(self):
        return request.env["athera.helpdesk.team"].sudo().search([("use_portal", "=", True)])

    @http.route(["/my/tickets", "/my/tickets/page/<int:page>"], type="http", auth="user", website=True)
    def portal_my_tickets(self, page=1, filterby="open", **kw):
        Ticket = request.env[TICKET]
        filters = {
            "open": {"label": request.env._("Open"), "domain": [("is_closed", "=", False)]},
            "closed": {"label": request.env._("Closed"), "domain": [("is_closed", "=", True)]},
            "all": {"label": request.env._("All"), "domain": []},
        }
        filterby = filterby if filterby in filters else "open"
        domain = self._ticket_domain() + filters[filterby]["domain"]
        count = Ticket.search_count(domain)
        pager = portal_pager(
            url="/my/tickets", url_args={"filterby": filterby}, total=count, page=page, step=self._items_per_page
        )
        tickets = Ticket.search(domain, order="id desc", limit=self._items_per_page, offset=pager["offset"])
        values = self._prepare_portal_layout_values()
        values.update(
            {
                "tickets": tickets.sudo(),  # searched with the portal user's rights; sudo to show stage names
                "page_name": "athera_ticket",
                "pager": pager,
                "default_url": "/my/tickets",
                "searchbar_filters": filters,
                "filterby": filterby,
                "can_create": bool(self._portal_teams()),
            }
        )
        return request.render("athera_helpdesk.portal_my_tickets", values)

    @http.route(["/my/tickets/<int:ticket_id>"], type="http", auth="public", website=True)
    def portal_my_ticket(self, ticket_id, access_token=None, **kw):
        try:
            ticket_sudo = self._document_check_access(TICKET, ticket_id, access_token=access_token)
        except (AccessError, MissingError):
            return request.redirect("/my")
        values = self._get_page_view_values(
            ticket_sudo,
            access_token,
            {"ticket": ticket_sudo, "page_name": "athera_ticket", "error": kw.get("error")},
            "my_tickets_history",
            False,
            **kw,
        )
        return request.render("athera_helpdesk.portal_my_ticket", values)

    @http.route(["/my/tickets/<int:ticket_id>/close"], type="http", auth="public", methods=["POST"], website=True)
    def portal_close_ticket(self, ticket_id, access_token=None, **kw):
        try:
            ticket_sudo = self._document_check_access(TICKET, ticket_id, access_token=access_token)
        except (AccessError, MissingError):
            return request.redirect("/my")
        try:
            ticket_sudo.action_portal_close()
        except UserError:
            return request.redirect(f"/my/tickets/{ticket_id}?error=close")
        return request.redirect(ticket_sudo.get_portal_url())

    @http.route(["/my/tickets/new"], type="http", auth="user", methods=["GET", "POST"], website=True)
    def portal_new_ticket(self, **post):
        teams = self._portal_teams()
        values = self._prepare_portal_layout_values()
        values.update({"teams": teams, "page_name": "athera_ticket", "error": {}, "post": post})
        if request.httprequest.method != "POST":
            return request.render("athera_helpdesk.portal_new_ticket", values)
        team = teams.filtered(lambda t: str(t.id) == post.get("team_id"))[:1]
        subject = (post.get("name") or "").strip()
        if not team:
            values["error"]["team_id"] = True
        if not subject:
            values["error"]["name"] = True
        if values["error"]:
            return request.render("athera_helpdesk.portal_new_ticket", values)
        partner = request.env.user.partner_id
        ticket = (
            request.env[TICKET]
            .sudo()
            .with_company(team.company_id)
            .create(
                {
                    "name": subject,
                    "team_id": team.id,
                    "partner_id": partner.id,
                    "description": plaintext2html(post.get("description") or ""),
                }
            )
        )
        return request.redirect(ticket.get_portal_url())
