from datetime import datetime, timedelta

from freezegun import freeze_time

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged

VIEWS = ("list", "form", "kanban", "calendar", "pivot", "graph", "search", "activity")
# Friday 2026-12-18 15:00 WIB (UTC+7) = 08:00 UTC; calendar Mon–Fri 08–12 and 13–17 WIB.
FRIDAY_3PM = datetime(2026, 12, 18, 8, 0)


class HelpdeskCase(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.tz = "Asia/Jakarta"
        cls.calendar = cls.env["resource.calendar"].create(
            {
                "name": "Office WIB",
                "company_id": cls.company.id,
                "calendar_type": "fixed",
                "attendance_ids": [Command.clear()]
                + [
                    Command.create({"dayofweek": str(day), "hour_from": start, "hour_to": end})
                    for day in range(5)
                    for start, end in ((8, 12), (13, 17))
                ],
            }
        )
        cls.agent = new_test_user(cls.env, "hd_agent", groups="athera_helpdesk.group_user", company_id=cls.company.id)
        cls.agent2 = new_test_user(cls.env, "hd_agent2", groups="athera_helpdesk.group_user", company_id=cls.company.id)
        cls.outsider = new_test_user(
            cls.env, "hd_outsider", groups="athera_helpdesk.group_user", company_id=cls.company.id
        )
        cls.manager = new_test_user(
            cls.env, "hd_manager", groups="athera_helpdesk.group_manager", company_id=cls.company.id
        )
        cls.stage_new = cls.env.ref("athera_helpdesk.stage_new")
        cls.stage_progress = cls.env.ref("athera_helpdesk.stage_in_progress")
        cls.stage_waiting = cls.env.ref("athera_helpdesk.stage_waiting")
        cls.stage_solved = cls.env.ref("athera_helpdesk.stage_solved")
        cls.team = cls.env["athera.helpdesk.team"].create(
            {
                "name": "Support Test",
                "calendar_id": cls.calendar.id,
                "member_ids": [Command.set((cls.agent | cls.agent2).ids)],
                "leader_id": cls.manager.id,
            }
        )
        cls.segment = cls.env["res.partner.category"].create({"name": "Segmen UMKM (test)"})
        cls.customer_co = cls.env["res.partner"].create(
            {"name": "PT Pelanggan Test", "is_company": True, "category_id": [Command.set(cls.segment.ids)]}
        )
        cls.customer = cls.env["res.partner"].create(
            {"name": "Budi Test", "email": "budi@pelanggan.test", "parent_id": cls.customer_co.id}
        )
        cls.other_customer = cls.env["res.partner"].create({"name": "Ani Lain", "email": "ani@lain.test"})
        cls.sla_response = cls.env["athera.helpdesk.sla"].create(
            {
                "name": "UMKM first response 4h",
                "team_id": cls.team.id,
                "partner_category_ids": [Command.set(cls.segment.ids)],
                "target": "first_response",
                "time": 4,
            }
        )

    def _ticket(self, at=FRIDAY_3PM, **vals):
        """Ticket created at `at` (naive UTC), with SLA deadlines from that time."""
        with freeze_time(at):
            ticket = self.env["athera.helpdesk.ticket"].create(
                {"name": "Printer error", "team_id": self.team.id, "partner_id": self.customer.id, **vals}
            )
            self.env.cr.execute("UPDATE athera_helpdesk_ticket SET create_date = %s WHERE id = %s", (at, ticket.id))
            ticket.invalidate_recordset(["create_date"])
            ticket.sla_status_ids._start()
        return ticket

    def _line(self, ticket, sla):
        return ticket.sla_status_ids.filtered(lambda s: s.sla_id == sla)


@tagged("post_install", "-at_install")
class TestHelpdesk(HelpdeskCase):
    def test_defaults_and_sequence(self):
        self.assertEqual(len(self.team.stage_ids), 5, "new team gets the shared default stages")
        ticket = self._ticket()
        self.assertTrue(ticket.number.startswith("HD/"))
        self.assertEqual(ticket.stage_id, self.stage_new)
        self.assertEqual(ticket.email_from, "budi@pelanggan.test")
        self.assertIn(self.customer, ticket.message_partner_ids)
        second = self._ticket()
        self.assertNotEqual(ticket.number, second.number)

    def test_sla_matching(self):
        tagged_sla = self.env["athera.helpdesk.sla"].create(
            {
                "name": "Urgent bug",
                "team_id": self.team.id,
                "priority": "3",
                "tag_ids": [Command.create({"name": "Bug (test)"})],
                "target": "stage",
                "stage_id": self.stage_solved.id,
                "time": 8,
            }
        )
        ticket = self._ticket()
        self.assertEqual(ticket.sla_status_ids.sla_id, self.sla_response, "segment tag via the customer's company")
        other = self._ticket(partner_id=self.other_customer.id)
        self.assertFalse(other.sla_status_ids, "customer without the segment tag")
        ticket.write({"priority": "3", "tag_ids": [Command.set(tagged_sla.tag_ids.ids)]})
        self.assertEqual(ticket.sla_status_ids.sla_id, self.sla_response | tagged_sla)
        ticket.priority = "2"
        self.assertEqual(ticket.sla_status_ids.sla_id, self.sla_response, "open line dropped when no longer matching")
        self.team.use_sla = False
        self.assertFalse(self._ticket().sla_status_ids, "team without SLA policies")

    def test_first_response_in_working_hours_with_holiday(self):
        ticket = self._ticket(user_id=self.agent.id)
        line = self._line(ticket, self.sla_response)
        # Fri 15–17 (2h) + Mon 08–10 WIB = Mon 2026-12-21 03:00 UTC.
        self.assertEqual(line.deadline, datetime(2026, 12, 21, 3, 0))
        self.env["resource.calendar.leaves"].create(
            {
                "name": "Public holiday (test)",
                "calendar_id": self.calendar.id,
                "date_from": datetime(2026, 12, 20, 17, 0),  # Mon 00:00 WIB
                "date_to": datetime(2026, 12, 21, 16, 59, 59),  # Mon 23:59 WIB
            }
        )
        line._start()
        self.assertEqual(line.deadline, datetime(2026, 12, 22, 3, 0), "holiday skipped: Tuesday 10:00 WIB")
        self.assertEqual(ticket.sla_deadline, line.deadline)

        with freeze_time(datetime(2026, 12, 22, 1, 0)):
            ticket.with_user(self.agent).message_post(body="Checking internally", subtype_xmlid="mail.mt_note")
            self.assertEqual(line.status, "ongoing", "an internal note is no response")
            ticket.message_post(
                body="Thanks", author_id=self.customer.id, message_type="comment", subtype_xmlid="mail.mt_comment"
            )
            self.assertEqual(line.status, "ongoing", "the customer's own message is no response")
            ticket.with_user(self.agent).message_post(
                body="We are on it", message_type="comment", subtype_xmlid="mail.mt_comment"
            )
        self.assertEqual(line.status, "reached")
        self.assertEqual(ticket.date_first_response, datetime(2026, 12, 22, 1, 0))
        # Fri 15–17 (2h) + Tue 08:00 WIB (01:00 UTC) = 2 working hours.
        self.assertAlmostEqual(ticket.hours_first_response, 2.0, places=2)
        self.assertAlmostEqual(line.hours_to_reach, 2.0, places=2)
        self.assertTrue(ticket.sla_reached)

    def test_missed_deadline_cron(self):
        ticket = self._ticket(user_id=self.agent.id)
        with freeze_time(datetime(2026, 12, 21, 2, 0)):
            self.env["athera.helpdesk.sla.status"]._cron_check_deadlines()
        self.assertEqual(ticket.sla_status_ids.status, "ongoing", "not late yet")
        with freeze_time(datetime(2026, 12, 21, 4, 0)):
            self.env["athera.helpdesk.sla.status"]._cron_check_deadlines()
        self.assertEqual(ticket.sla_status_ids.status, "failed")
        self.assertTrue(ticket.sla_failed)
        self.assertEqual(ticket.activity_ids.user_id, self.agent, "SLA alert for the assignee")
        with freeze_time(datetime(2026, 12, 21, 5, 0)):
            ticket.with_user(self.agent).message_post(
                body="Sorry", message_type="comment", subtype_xmlid="mail.mt_comment"
            )
        self.assertEqual(ticket.sla_status_ids.status, "failed", "a late response stays failed")
        unassigned = self._ticket()
        with freeze_time(datetime(2026, 12, 21, 4, 0)):
            self.env["athera.helpdesk.sla.status"]._cron_check_deadlines()
        self.assertEqual(unassigned.activity_ids.user_id, self.manager, "no assignee: team leader")

    def test_stage_target_and_excluded_stage(self):
        sla = self.env["athera.helpdesk.sla"].create(
            {
                "name": "Solve in 8h",
                "team_id": self.team.id,
                "target": "stage",
                "stage_id": self.stage_solved.id,
                "time": 8,
                "exclude_stage_ids": [Command.set(self.stage_waiting.ids)],
            }
        )
        ticket = self._ticket(partner_id=self.other_customer.id)
        line = self._line(ticket, sla)
        # Fri 15–17 (2h) + Mon 08–12, 13–15 (6h) = Mon 15:00 WIB = 08:00 UTC.
        self.assertEqual(line.deadline, datetime(2026, 12, 21, 8, 0))
        with freeze_time(datetime(2026, 12, 21, 2, 0)):  # Mon 09:00 WIB: 3h used, 5h left
            ticket.stage_id = self.stage_waiting
        self.assertTrue(line.date_paused)
        self.assertFalse(ticket.sla_deadline, "paused lines have no running deadline")
        with freeze_time(datetime(2026, 12, 22, 1, 0)):  # Tue 08:00 WIB
            ticket.stage_id = self.stage_progress
        self.assertFalse(line.date_paused)
        self.assertEqual(line.deadline, datetime(2026, 12, 22, 7, 0), "5h left from Tue 08:00 WIB = 14:00 WIB")
        with freeze_time(datetime(2026, 12, 22, 6, 0)):
            ticket.action_close()
        self.assertEqual(ticket.stage_id, self.stage_solved)
        self.assertEqual(line.status, "reached")
        self.assertTrue(ticket.date_closed)
        self.assertGreater(ticket.hours_close, 0)

        with freeze_time(datetime(2026, 12, 23, 6, 0)):
            ticket.action_reopen()
        self.assertEqual(ticket.stage_id, self.stage_new)
        self.assertFalse(ticket.date_closed)
        self.assertEqual(line.status, "failed", "reopened after its deadline: the stage target is open again and late")

    def test_reopen_keeps_failed_and_first_response(self):
        ticket = self._ticket()
        with freeze_time(datetime(2026, 12, 18, 9, 0)):
            ticket.with_user(self.agent).message_post(
                body="Hi", message_type="comment", subtype_xmlid="mail.mt_comment"
            )
            ticket.action_close()
            ticket.action_reopen()
        self.assertEqual(self._line(ticket, self.sla_response).status, "reached", "first response stays reached")

    def test_balanced_assignment(self):
        self.team.assign_method = "balanced"
        first = self._ticket()
        self.assertEqual(first.user_id, self.agent, "tie: lowest id")
        self.assertTrue(first.date_assign)
        second = self._ticket()
        self.assertEqual(second.user_id, self.agent2, "fewest open tickets")
        first.action_close()
        self.assertEqual(self._ticket().user_id, self.agent, "closed tickets do not count")
        self.team.assign_method = "manual"
        self.assertFalse(self._ticket().user_id)

    def test_auto_close(self):
        self.team.write({"auto_close": True, "auto_close_days": 7})
        ticket = self._ticket()
        recent = self._ticket(at=datetime.now())  # not FRIDAY_3PM: that date ages past auto_close_days
        self.env.cr.execute(
            "UPDATE athera_helpdesk_ticket SET date_last_activity = %s WHERE id = %s",
            (datetime.now() - timedelta(days=8), ticket.id),
        )
        ticket.invalidate_recordset(["date_last_activity"])
        self.env["athera.helpdesk.team"]._cron_auto_close()
        self.assertTrue(ticket.is_closed)
        self.assertEqual(ticket.stage_id, self.stage_solved)
        self.assertFalse(recent.is_closed, "active ticket stays open")
        self.team.auto_close_stage_ids = self.stage_waiting
        other = self._ticket()
        self.env.cr.execute(
            "UPDATE athera_helpdesk_ticket SET date_last_activity = %s WHERE id = %s",
            (datetime.now() - timedelta(days=8), other.id),
        )
        other.invalidate_recordset(["date_last_activity"])
        self.env["athera.helpdesk.team"]._cron_auto_close()
        self.assertFalse(other.is_closed, "only tickets in the chosen stages")

    def test_rating_request_on_closed_stage(self):
        self.team.use_rating = True
        ticket = self._ticket(user_id=self.agent.id)
        ticket.action_close()
        rating = ticket.rating_ids
        self.assertEqual(len(rating), 1)
        self.assertEqual(rating.partner_id, self.customer)
        self.assertTrue(rating.access_token)
        rating.sudo().write({"rating": 5, "consumed": True})
        self.team.invalidate_recordset(["rating_avg"])
        self.assertEqual(self.team.rating_avg, 5)
        no_rating = self._ticket()
        self.team.use_rating = False
        no_rating.action_close()
        self.assertFalse(no_rating.rating_ids)

    def test_alias_and_reply(self):
        domain = self.env["mail.alias.domain"].create({"name": "helpdesk.test"})
        self.company.alias_domain_id = domain
        self.team.write({"alias_name": "support-test", "alias_domain_id": domain.id})
        self.assertEqual(self.team.alias_email, "support-test@helpdesk.test")
        raw = (
            "From: Citra <citra@baru.test>\r\nTo: support-test@helpdesk.test\r\n"
            "Subject: Cannot log in\r\nMessage-ID: <first-hd-test@baru.test>\r\n"
            "Content-Type: text/plain\r\n\r\nPassword reset does not work.\r\n"
        )
        ticket = self.env["mail.thread"].message_process(False, raw)
        self.assertEqual(ticket._name, "athera.helpdesk.ticket")
        self.assertEqual(ticket.team_id, self.team)
        self.assertEqual(ticket.name, "Cannot log in")
        self.assertEqual(ticket.partner_id.email, "citra@baru.test", "customer created from the sender")
        reply = (
            "From: Citra <citra@baru.test>\r\nTo: support-test@helpdesk.test\r\n"
            "Subject: Re: Cannot log in\r\nMessage-ID: <second-hd-test@baru.test>\r\n"
            "In-Reply-To: <first-hd-test@baru.test>\r\nReferences: <first-hd-test@baru.test>\r\n"
            "Content-Type: text/plain\r\n\r\nStill broken.\r\n"
        )
        self.assertEqual(self.env["mail.thread"].message_process(False, reply), ticket)
        self.assertEqual(self.env["athera.helpdesk.ticket"].search_count([("team_id", "=", self.team.id)]), 1)
        self.assertFalse(ticket.date_first_response, "customer mail is no response")

    def test_record_rules(self):
        private = self.env["athera.helpdesk.team"].create(
            {"name": "Private", "visibility": "members", "member_ids": [Command.set(self.agent.ids)]}
        )
        ticket = self._ticket(team_id=private.id)
        Ticket = self.env["athera.helpdesk.ticket"]
        self.assertEqual(Ticket.with_user(self.agent).search([("id", "=", ticket.id)]), ticket)
        self.assertFalse(Ticket.with_user(self.outsider).search([("id", "=", ticket.id)]))
        self.assertEqual(Ticket.with_user(self.manager).search([("id", "=", ticket.id)]), ticket)
        public = self._ticket()
        self.assertTrue(Ticket.with_user(self.outsider).search([("id", "=", public.id)]), "internal team")
        with self.assertRaises(AccessError):
            self.env["athera.helpdesk.sla"].with_user(self.agent).create(
                {"name": "x", "team_id": self.team.id, "time": 1}
            )
        other_company = self.env["res.company"].create({"name": "Other Co (test)"})
        foreign_team = self.env["athera.helpdesk.team"].create({"name": "Foreign", "company_id": other_company.id})
        foreign = self._ticket(team_id=foreign_team.id, partner_id=self.other_customer.id)
        self.assertFalse(Ticket.with_user(self.manager).search([("id", "=", foreign.id)]), "other company")

    def test_portal_access_and_close(self):
        portal = new_test_user(self.env, "hd_portal", groups="base.group_portal")
        portal.partner_id.parent_id = self.customer_co
        mine = self._ticket()
        foreign = self._ticket(partner_id=self.other_customer.id)
        Ticket = self.env["athera.helpdesk.ticket"].with_user(portal)
        self.assertEqual(Ticket.search([]), mine, "same company tickets only")
        with self.assertRaises(UserError):
            mine.with_user(portal).action_portal_close()
        self.team.portal_close = True
        mine.with_user(portal).action_portal_close()
        self.assertTrue(mine.is_closed)
        with self.assertRaises(AccessError):
            foreign.with_user(portal).check_access("read")

    def test_overview_and_counts(self):
        ticket = self._ticket(priority="3")
        self.assertEqual(self.team.open_count, 1)
        self.assertEqual(self.team.urgent_count, 1)
        self.assertEqual(self.team.unassigned_count, 1)
        self.assertEqual(ticket.partner_ticket_count, 1)
        self.assertEqual(self.customer_co.athera_ticket_count, 1)
        self.assertEqual(ticket.sla_count, 1)
        # Reply within the 4 h deadline (Monday 10:00 WIB): run at a fixed time, not the real clock.
        with freeze_time(FRIDAY_3PM + timedelta(hours=1)):
            ticket.with_user(self.agent).message_post(
                body="Hi", message_type="comment", subtype_xmlid="mail.mt_comment"
            )
            ticket.action_close()
            self.env["athera.helpdesk.overview"].action_open()
            overview = self.env["athera.helpdesk.overview"].search([("company_id", "=", self.company.id)])
            [figures] = overview.overview_figures()
        self.assertEqual(figures["open_count"], 0)
        self.assertEqual(figures["closed_month"], 1)
        self.assertEqual(figures["sla_success_rate"], 100.0)

    def test_views_and_menus_as_user(self):
        for model, views in (
            ("athera.helpdesk.ticket", VIEWS),
            ("athera.helpdesk.team", ("list", "form", "kanban")),
            ("athera.helpdesk.sla.status", ("list", "form", "pivot", "graph", "search")),
            ("athera.helpdesk.sla", ("list", "form", "search")),
            ("athera.helpdesk.overview", ("kanban",)),
        ):
            for view in views:
                self.env[model].with_user(self.manager).get_view(view_type=view)
        for xmlid in ("action_ticket_my", "action_ticket_all", "action_team_dashboard"):
            action = self.env.ref(f"athera_helpdesk.{xmlid}")
            self.env[action.res_model].with_user(self.agent).search([])
        menu = self.env.ref("athera_helpdesk.menu_root")
        visible = self.env["ir.ui.menu"].with_user(self.agent)._visible_menu_ids()
        self.assertIn(menu.id, visible)
        self.assertNotIn(self.env.ref("athera_helpdesk.menu_config").id, visible)


@tagged("post_install", "-at_install")
class TestHelpdeskPortalHttp(HttpCase):
    def test_portal_pages(self):
        team = self.env.ref("athera_helpdesk.team_support")
        company = self.env["res.partner"].create({"name": "PT Portal Http", "is_company": True})
        user = new_test_user(self.env, "hd_portal_http", groups="base.group_portal", password="hd_portal_http_pw")
        user.partner_id.parent_id = company
        ticket = self.env["athera.helpdesk.ticket"].create(
            {"name": "Existing issue", "team_id": team.id, "partner_id": user.partner_id.id}
        )
        self.authenticate("hd_portal_http", "hd_portal_http_pw")
        page = self.url_open("/my/tickets")
        self.assertEqual(page.status_code, 200)
        self.assertIn(ticket.number, page.text)
        self.assertEqual(self.url_open(f"/my/tickets/{ticket.id}").status_code, 200)
        response = self.url_open(
            "/my/tickets/new",
            data={
                "team_id": team.id,
                "name": "New from portal",
                "description": "Line one",
                "csrf_token": self.csrf_token(),
            },
        )
        self.assertEqual(response.status_code, 200)
        created = self.env["athera.helpdesk.ticket"].search([("name", "=", "New from portal")])
        self.assertEqual(created.partner_id, user.partner_id)
        self.assertEqual(created.team_id, team)
