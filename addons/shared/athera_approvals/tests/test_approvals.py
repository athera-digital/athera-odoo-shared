from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, new_test_user, tagged

VIEWS = ("list", "form", "pivot", "graph", "search", "kanban", "calendar")


@tagged("post_install", "-at_install")
class TestAtheraApprovals(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.requester = new_test_user(cls.env, "apr_requester", groups="base.group_user", company_id=cls.company.id)
        cls.lead = new_test_user(cls.env, "apr_lead", groups="base.group_user", company_id=cls.company.id)
        cls.finance = new_test_user(cls.env, "apr_finance", groups="base.group_user", company_id=cls.company.id)
        cls.director = new_test_user(cls.env, "apr_director", groups="base.group_user", company_id=cls.company.id)
        cls.outsider = new_test_user(cls.env, "apr_outsider", groups="base.group_user", company_id=cls.company.id)
        cls.manager = new_test_user(
            cls.env, "apr_manager", groups="athera_approvals.group_manager", company_id=cls.company.id
        )
        cls.category = cls.env["athera.approval.category"].create(
            {
                "name": "Purchase Test",
                "code": "PT",
                "has_amount": "required",
                "approval_mode": "ordered",
                "approver_ids": [
                    Command.create({"user_id": cls.lead.id, "level": 1, "required": True}),
                    Command.create({"user_id": cls.finance.id, "level": 2}),
                    Command.create({"user_id": cls.director.id, "level": 3, "required": True, "amount_min": 5_000_000}),
                ],
            }
        )

    def _request(self, amount=1_000_000, category=None, user=None, **vals):
        return (
            self.env["athera.approval.request"]
            .with_user(user or self.requester)
            .create({"subject": "Laptop", "category_id": (category or self.category).id, "amount": amount, **vals})
        )

    def _status(self, request):
        return {a.user_id.login: a.status for a in request.sudo().approver_ids}

    def _todo_users(self, request):
        return set(request.sudo().activity_ids.user_id.mapped("login"))

    def test_user_is_approvals_user_by_default(self):
        self.assertTrue(self.requester.has_group("athera_approvals.group_user"))
        self.assertFalse(self.requester.has_group("athera_approvals.group_manager"))

    def test_required_fields_and_document(self):
        req = self._request(amount=0)
        with self.assertRaisesRegex(UserError, "Amount"):
            req.action_submit()
        doc_type = self.env["athera.approval.category"].create(
            {
                "name": "Contract Test",
                "code": "CT",
                "requirement_document": "required",
                "has_partner": "required",
                "approver_ids": [Command.create({"user_id": self.lead.id})],
            }
        )
        req = self._request(category=doc_type)
        with self.assertRaisesRegex(UserError, "Contact"):
            req.action_submit()
        req.partner_id = self.env["res.partner"].create({"name": "Vendor A"})
        with self.assertRaisesRegex(UserError, "document"):
            req.action_submit()
        self.env["ir.attachment"].create(
            {"name": "contract.txt", "raw": b"contract", "res_model": req._name, "res_id": req.id}
        )
        req.action_submit()
        self.assertEqual(req.state, "pending")
        self.assertTrue(req.name.startswith("CT/"))

    def test_sequence_per_type(self):
        a, b = self._request(), self._request()
        (a | b).action_submit()
        prefix, number = a.name.rsplit("/", 1)
        self.assertEqual(prefix, f"PT/{a.date_submitted.year}")
        self.assertEqual(b.name, f"{prefix}/{int(number) + 1:04d}")

    def test_amount_threshold_adds_director(self):
        small = self._request(amount=1_000_000)
        small.action_submit()
        self.assertEqual(set(self._status(small)), {"apr_lead", "apr_finance"})
        big = self._request(amount=7_500_000)
        big.action_submit()
        self.assertEqual(set(self._status(big)), {"apr_lead", "apr_finance", "apr_director"})

    def test_level_by_level(self):
        req = self._request(amount=7_500_000)
        req.action_submit()
        self.assertEqual(self._status(req), {"apr_lead": "pending", "apr_finance": "new", "apr_director": "new"})
        self.assertEqual(self._todo_users(req), {"apr_lead"})
        with self.assertRaisesRegex(UserError, "not your turn"):
            req.with_user(self.finance).action_approve()
        req.with_user(self.lead).action_approve()
        self.assertEqual(self._status(req)["apr_finance"], "pending")
        self.assertEqual(self._todo_users(req), {"apr_finance"})
        req.with_user(self.finance).action_approve()
        self.assertEqual(req.state, "pending")
        self.assertEqual(self._todo_users(req), {"apr_director"})
        req.with_user(self.director).action_approve()
        self.assertEqual(req.state, "approved")
        self.assertFalse(req.sudo().activity_ids)
        self.assertTrue(req.date_decided)

    def test_any_order_with_minimum(self):
        self.category.write({"approval_mode": "free", "approval_minimum": 2})
        req = self._request()
        req.action_submit()
        self.assertEqual(self._todo_users(req), {"apr_lead", "apr_finance"})
        req.with_user(self.finance).action_approve()
        self.assertEqual(req.state, "pending", "required lead still missing")
        req.with_user(self.lead).action_approve()
        self.assertEqual(req.state, "approved")

    def test_minimum_higher_than_required(self):
        self.category.write({"approval_mode": "free", "approval_minimum": 2})
        self.category.approver_ids.filtered(lambda a: a.user_id == self.finance).required = False
        req = self._request()
        req.action_submit()
        req.with_user(self.lead).action_approve()
        self.assertEqual(req.state, "pending", "minimum 2 not met with 1 approval")
        req.with_user(self.finance).action_approve()
        self.assertEqual(req.state, "approved")

    def test_refuse_needs_reason(self):
        req = self._request()
        req.action_submit()
        wizard = self.env["athera.approval.refuse"].with_user(self.lead).create({"request_id": req.id, "reason": " "})
        with self.assertRaisesRegex(UserError, "reason"):
            wizard.action_refuse()
        self.env["athera.approval.refuse"].with_user(self.lead).create(
            {"request_id": req.id, "reason": "Too expensive"}
        ).action_refuse()
        self.assertEqual(req.state, "refused")
        self.assertEqual(req.refuse_reason, "Too expensive")
        self.assertFalse(req.sudo().activity_ids)
        req.action_draft()
        req.action_submit()
        self.assertEqual(self._status(req)["apr_lead"], "pending")

    def test_withdraw(self):
        req = self._request()
        req.action_submit()
        req.with_user(self.lead).action_approve()
        self.assertEqual(self._status(req)["apr_finance"], "pending")
        req.with_user(self.lead).action_withdraw()
        self.assertEqual(self._status(req), {"apr_lead": "pending", "apr_finance": "new"})
        with self.assertRaises(UserError):
            req.with_user(self.finance).action_withdraw()

    def test_force_approve_manager_only(self):
        req = self._request()
        req.action_submit()
        with self.assertRaises(AccessError):
            req.with_user(self.lead).action_force_approve()
        req.with_user(self.manager).action_force_approve()
        self.assertEqual(req.state, "approved")
        self.assertIn("force", req.message_ids[0].body)

    def test_required_approver_kept(self):
        req = self._request()
        req.action_submit()
        lead_line = req.approver_ids.filtered(lambda a: a.user_id == self.lead)
        with self.assertRaisesRegex(UserError, "required approver"):
            lead_line.with_user(self.requester).unlink()
        req.write({"approver_ids": [Command.create({"user_id": self.outsider.id, "level": 1})]})
        self.assertEqual(self._status(req)["apr_outsider"], "pending")
        req.with_user(self.lead).action_approve()
        with self.assertRaisesRegex(UserError, "decided"):
            req.approver_ids.filtered(lambda a: a.user_id == self.lead).with_user(self.manager).unlink()

    def test_no_approver_refused(self):
        empty = self.env["athera.approval.category"].create({"name": "Empty", "code": "EM"})
        with self.assertRaisesRegex(UserError, "No approver"):
            self._request(category=empty).action_submit()

    def test_cancel_delete_archive(self):
        req = self._request()
        req.action_submit()
        with self.assertRaises(AccessError):
            req.with_user(self.outsider).sudo(False).action_cancel()
        req.action_cancel()
        self.assertEqual(req.state, "cancel")
        self.assertFalse(req.sudo().activity_ids)
        approved = self._request()
        approved.action_submit()
        approved.with_user(self.manager).action_force_approve()
        with self.assertRaisesRegex(UserError, "archive"):
            approved.unlink()
        approved.action_archive()
        req.unlink()

    def test_record_rules(self):
        mine = self._request()
        mine.action_submit()
        other = self._request(user=self.outsider)
        Request = self.env["athera.approval.request"]
        self.assertEqual(Request.with_user(self.requester).search([("id", "in", (mine | other).ids)]), mine)
        self.assertEqual(Request.with_user(self.lead).search([("id", "in", (mine | other).ids)]), mine)
        self.assertEqual(Request.with_user(self.manager).search([("id", "in", (mine | other).ids)]), mine | other)

    def test_dashboard_counts(self):
        req = self._request()
        req.action_submit()
        cat = self.category.with_user(self.lead)
        self.assertEqual(cat.to_review_count, 1)
        self.assertEqual(self.category.with_user(self.requester).my_pending_count, 1)
        action = cat.action_open_to_review()
        self.assertEqual(self.env["athera.approval.request"].with_user(self.lead).search(action["domain"]), req)
        self.assertEqual(cat.action_new_request()["context"]["default_category_id"], self.category.id)

    def test_overview_figures(self):
        req = self._request()
        req.action_submit()
        done = self._request()
        done.action_submit()
        done.with_user(self.manager).action_force_approve()
        self.env["athera.approval.overview"].with_user(self.manager).action_open()
        overview = self.env["athera.approval.overview"].search([("company_id", "=", self.company.id)])
        [fig] = overview.overview_figures()
        self.assertEqual(fig["pending_count"], 1)
        self.assertEqual(fig["approved_month"], 1)

    def test_product_lines(self):
        self.category.has_product = "optional"
        product = self.env["product.product"].create({"name": "Paper A4"})
        req = self._request(product_line_ids=[Command.create({"product_id": product.id, "quantity": 5})])
        self.assertEqual(req.product_line_ids.uom_id, product.uom_id)

    def test_requester_is_never_an_approver(self):
        """Security audit 2026-12-26: no self-approval by listing oneself as approver."""
        self.category.approver_ids.filtered(lambda a: a.user_id == self.lead).user_id = self.requester
        req = self._request()
        with self.assertRaises(UserError):
            req.write({"approver_ids": [Command.create({"user_id": self.requester.id, "level": 1})]})
        req.action_submit()  # the type's line for the requester is skipped, not an error
        self.assertNotIn("apr_requester", self._status(req))
        lead_req = self._request(user=self.lead, approver_ids=[Command.create({"user_id": self.finance.id})])
        with self.assertRaises(UserError):
            lead_req.approver_ids.with_user(self.manager).write({"user_id": self.lead.id})
        other = self._request(user=self.outsider)
        other.action_submit()
        with self.assertRaises(UserError):
            other.with_user(self.manager).write({"request_owner_id": self.finance.id})

    def test_decision_fields_only_through_actions(self):
        """RPC-style writes cannot skip the approval rules (security audit 2026-12-26)."""
        req = self._request()
        req.action_submit()
        mine = req.with_user(self.requester)
        for vals in ({"state": "approved"}, {"date_decided": "2026-12-26 00:00:00"}, {"refuse_reason": "x"}):
            with self.assertRaises(AccessError):
                mine.write(vals)
        lead_line = req.sudo().approver_ids.filtered(lambda a: a.user_id == self.lead)
        for user in (self.requester, self.lead):
            with self.assertRaises(AccessError):
                lead_line.with_user(user).write({"status": "approved"})
        with self.assertRaises(AccessError):
            self._request(state="approved")
        with self.assertRaises(AccessError):
            self.env["athera.approval.request"].with_user(self.requester).with_context(default_state="approved").create(
                {"subject": "Laptop", "category_id": self.category.id, "amount": 1_000_000}
            )
        with self.assertRaises(AccessError):
            self.env["athera.approval.approver"].with_user(self.requester).create(
                {"request_id": req.id, "user_id": self.outsider.id, "level": 1, "status": "approved"}
            )
        self.assertEqual(req.state, "pending")
        self.assertEqual(self._status(req)["apr_lead"], "pending")
        # the actions still work for the right users
        req.with_user(self.lead).action_approve()
        req.with_user(self.finance).action_approve()
        self.assertEqual(req.state, "approved")
        self.assertEqual(req.message_ids[:1].author_id, self.finance.partner_id)

    def test_product_line_record_rules(self):
        self.category.has_product = "optional"
        product = self.env["product.product"].create({"name": "Paper A4"})
        line = Command.create({"product_id": product.id, "quantity": 5})
        mine = self._request(product_line_ids=[line])
        other = self._request(user=self.outsider, product_line_ids=[line])
        Line = self.env["athera.approval.product.line"]
        ids = (mine | other).sudo().product_line_ids.ids
        self.assertEqual(Line.with_user(self.requester).search([("id", "in", ids)]), mine.product_line_ids)
        self.assertEqual(Line.with_user(self.manager).search([("id", "in", ids)]).ids, ids)
        with self.assertRaises(AccessError):
            other.sudo().product_line_ids.with_user(self.requester).write({"quantity": 1})

    def test_views_and_menus(self):
        for model, views in [
            ("athera.approval.request", VIEWS),
            ("athera.approval.category", ("list", "form", "search", "kanban")),
            ("athera.approval.overview", ("kanban",)),
            ("athera.approval.refuse", ("form",)),
        ]:
            result = self.env[model].with_user(self.requester).get_views([(False, v) for v in views])
            self.assertEqual(set(result["views"]), set(views), model)
        menus = self.env["ir.ui.menu"].with_user(self.requester)._visible_menu_ids()
        for xmlid in ("menu_root", "menu_overview", "menu_my_requests", "menu_to_review"):
            self.assertIn(self.env.ref(f"athera_approvals.{xmlid}").id, menus)
        self.assertNotIn(self.env.ref("athera_approvals.menu_config").id, menus)
        manager_menus = self.env["ir.ui.menu"].with_user(self.manager)._visible_menu_ids()
        self.assertIn(self.env.ref("athera_approvals.menu_category").id, manager_menus)
        for xmlid in ("action_my_requests", "action_to_review", "action_category_dashboard"):
            action = self.env.ref(f"athera_approvals.{xmlid}")
            self.env[action.res_model].with_user(self.requester).search([])
        self.assertTrue(self.env.ref("athera_approvals.category_general").active)
