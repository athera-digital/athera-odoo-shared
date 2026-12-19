# Approvals demo scenario (erp-product Phase 5 step B1.3, docs/PHASE5.md), for `odoo shell`:
#
#   odoo shell -d <db> --no-http < scripts/demo/approvals.py
#
# Needs: l10n_id, purchase, hr, athera_approvals (+ glues athera_approvals_purchase / _account / _hr) installed.
# Creates the fictitious PKP company "Niaga Demo Athera" once (existing companies are not touched), four demo users
# without password (staff, supervisor, finance manager, director; the staff's employee reports to the supervisor) and
# five approval types of the company:
# - Perjalanan Dinas (level by level, employee's manager first, then finance): a trip request goes level 1 -> level 2;
#   finance deciding out of turn is refused;
# - Kasbon (any order, one approval enough, document required): submit without document refused, refused by finance
#   with a reason, back to draft, submitted again, approved by the supervisor;
# - Permintaan Pembelian: approved purchase request -> one draft RFQ per vendor (product vendor, else request contact);
# - Persetujuan PO from 10,000,000 (director joins from 50,000,000): 5 M confirms directly, 20 M approved through the
#   request, 60 M refused by the director (stays To Approve), 15 M left waiting for the supervisor;
# - Persetujuan Pembayaran from 25,000,000: a 30 M vendor payment cannot be confirmed before approval, can after;
#   a 10 M payment is posted directly.
# Then checks every step and prints "CHECK ok ..." lines. Run it again to re-check the end state only.
from odoo import Command, fields
from odoo.exceptions import UserError

COMPANY = "Niaga Demo Athera"
USERS = {  # key: (login, name)
    "staff": ("niaga.demo.staf", "Staf Pengadaan (demo)"),
    "lead": ("niaga.demo.supervisor", "Supervisor Operasional (demo)"),
    "finance": ("niaga.demo.keuangan", "Manajer Keuangan (demo)"),
    "director": ("niaga.demo.direktur", "Direktur (demo)"),
}
VENDOR_A, VENDOR_B = "PT Pemasok Kertas Contoh (demo)", "CV Toko Alat Kantor Contoh (demo)"
PAPER, TONER = "Kertas A4 80 g (demo)", "Toner Printer (demo)"
TRIP, CASH, PURCHASE_REQUEST = "Perjalanan Dinas (demo)", "Kasbon (demo)", "Permintaan Pembelian (demo)"
PO_APPROVAL, PAYMENT_APPROVAL = "Persetujuan PO (demo)", "Persetujuan Pembayaran (demo)"
PO_FROM, DIRECTOR_FROM, PAYMENT_FROM = 10_000_000, 50_000_000, 25_000_000
PO_AMOUNTS = {"small": 5_000_000, "approved": 20_000_000, "refused": 60_000_000, "waiting": 15_000_000}
PAYMENTS = {"big": 30_000_000, "small": 10_000_000}
REFUSE_CASH = "Lampiran belum berisi rincian biaya."
REFUSE_PO = "Harga di atas penawaran pembanding."


def check(ok, message):
    if not ok:
        raise AssertionError(message)
    print(f"CHECK ok {message}")


def refused(env, call, message):
    try:
        with env.cr.savepoint():
            call()
    except UserError:
        check(True, message)
        return
    raise AssertionError(f"not refused: {message}")


def find(env, model, name, company):
    return env[model].search([("name", "=", name), ("company_id", "=", company.id)], limit=1)


def user(env, key):
    return env["res.users"].search([("login", "=", USERS[key][0])], limit=1)


def setup(env):
    idr = env.ref("base.IDR")
    idr.active = True
    company = env["res.company"].create(
        {
            "name": COMPANY,
            "country_id": env.ref("base.id").id,
            "currency_id": idr.id,
            "street": "Jl. Contoh Niaga No. 10 (fiktif)",
            "city": "Surabaya",
            "phone": "031000010",
            "vat": "0000000000000010",  # fictitious NPWP (16 digits)
        }
    )
    env.user.company_ids |= company
    env = env(context=dict(env.context, allowed_company_ids=[company.id]))
    env["account.chart.template"].try_loading("id", company=company, install_demo=False)
    if "stock.warehouse" in env and not env["stock.warehouse"].search([("company_id", "=", company.id)]):
        # with Inventory installed an RFQ needs the company's receipt type; CE 20 adds no warehouse to a new company
        env["stock.warehouse"].create({"name": "Gudang Niaga (demo)", "code": "NIAGA", "company_id": company.id})
    for login, name in USERS.values():
        env["res.users"].with_context(no_reset_password=True).create(
            {
                "login": login,
                "name": name,
                "company_id": company.id,
                "company_ids": [Command.set(company.ids)],
                "group_ids": [Command.set(env.ref("base.group_user").ids)],
            }
        )
    lead = env["hr.employee"].create(
        {"name": USERS["lead"][1], "user_id": user(env, "lead").id, "company_id": company.id}
    )
    env["hr.employee"].create(
        {"name": USERS["staff"][1], "user_id": user(env, "staff").id, "company_id": company.id, "parent_id": lead.id}
    )
    vendors = {
        name: env["res.partner"].create(
            {"name": name, "company_id": company.id, "is_company": True, "country_id": env.ref("base.id").id}
        )
        for name in (VENDOR_A, VENDOR_B)
    }
    for name, price, vendor in ((PAPER, 50_000, vendors[VENDOR_A]), (TONER, 1_000_000, None)):
        env["product.product"].create(
            {
                "name": name,
                "type": "consu",
                "company_id": company.id,
                "standard_price": price,
                "taxes_id": [Command.clear()],
                "supplier_taxes_id": [Command.clear()],
                "seller_ids": [Command.create({"partner_id": vendor.id, "price": price})] if vendor else [],
            }
        )
    return company


def categories(env, company):
    lead, finance, director = (user(env, k) for k in ("lead", "finance", "director"))
    Category = env["athera.approval.category"]
    common = {"company_id": company.id}
    Category.create(
        [
            {
                **common,
                "name": TRIP,
                "code": "PD",
                "has_period": "required",
                "has_amount": "required",
                "has_location": "required",
                "approval_mode": "ordered",
                "manager_approval": True,
                "approval_minimum": 2,
                "approver_ids": [Command.create({"user_id": finance.id, "level": 2, "required": True})],
            },
            {
                **common,
                "name": CASH,
                "code": "KB",
                "has_amount": "required",
                "requirement_document": "required",
                "approval_mode": "free",
                "approver_ids": [
                    Command.create({"user_id": lead.id, "level": 1}),
                    Command.create({"user_id": finance.id, "level": 1}),
                ],
            },
            {
                **common,
                "name": PURCHASE_REQUEST,
                "code": "PP",
                "kind": "purchase_request",
                "has_product": "required",
                "has_partner": "optional",
                "approver_ids": [Command.create({"user_id": lead.id, "level": 1, "required": True})],
            },
            {
                **common,
                "name": PO_APPROVAL,
                "code": "APO",
                "kind": "purchase_order",
                "has_amount": "required",
                "has_partner": "optional",
                "trigger_amount": PO_FROM,
                "approver_ids": [
                    Command.create({"user_id": lead.id, "level": 1, "required": True}),
                    Command.create({"user_id": director.id, "level": 2, "required": True, "amount_min": DIRECTOR_FROM}),
                ],
            },
            {
                **common,
                "name": PAYMENT_APPROVAL,
                "code": "APB",
                "kind": "payment",
                "has_amount": "required",
                "has_partner": "optional",
                "trigger_amount": PAYMENT_FROM,
                "approver_ids": [Command.create({"user_id": finance.id, "level": 1, "required": True})],
            },
        ]
    )


def status(request):
    return {a.user_id.login: a.status for a in request.sudo().approver_ids}


def todo(request):
    return set(request.sudo().activity_ids.user_id.mapped("login"))


def login(key):
    return USERS[key][0]


def request(env, company, key, category, **vals):
    return (
        env["athera.approval.request"]
        .with_user(user(env, key))
        .create({"category_id": find(env, "athera.approval.category", category, company).id, **vals})
    )


def scenario_trip(env, company, today):
    trip = request(
        env,
        company,
        "staff",
        TRIP,
        subject="Kunjungan pelanggan Malang (demo)",
        amount=3_500_000,
        location="Malang",
        date_start=fields.Datetime.to_datetime(today),
    )
    refused(env, trip.action_submit, "trip without period end refused on submit")
    trip.date_end = fields.Datetime.add(trip.date_start, days=2)
    trip.action_submit()
    check(
        status(trip) == {login("lead"): "pending", login("finance"): "new"},
        f"trip {trip.name}: supervisor (employee's manager) level 1 to approve, finance level 2 waits",
    )
    check(todo(trip) == {login("lead")}, "trip: activity only for the supervisor")
    refused(env, trip.with_user(user(env, "finance")).action_approve, "trip: finance approving out of turn refused")
    trip.with_user(user(env, "lead")).action_approve()
    check(
        trip.state == "pending" and todo(trip) == {login("finance")},
        "trip: after level 1 the activity moves to finance",
    )
    trip.with_user(user(env, "finance")).action_approve()


def scenario_cash(env, company):
    cash = request(env, company, "staff", CASH, subject="Kasbon pameran dagang (demo)", amount=2_000_000)
    refused(env, cash.action_submit, "cash advance without document refused on submit")
    env["ir.attachment"].create(
        {"name": "rincian-kasbon.txt", "raw": b"Kasbon pameran (demo)", "res_model": cash._name, "res_id": cash.id}
    )
    cash.action_submit()
    check(
        set(status(cash).values()) == {"pending"} and todo(cash) == {login("lead"), login("finance")},
        f"cash advance {cash.name}: any order, both approvers to approve at once",
    )
    refused(
        env, lambda: cash.with_user(user(env, "finance"))._refuse(" "), "cash advance: refusal without reason refused"
    )
    cash.with_user(user(env, "finance"))._refuse(REFUSE_CASH)
    check(cash.state == "refused" and not todo(cash), "cash advance refused by finance with a reason, activities gone")
    cash.action_draft()
    cash.action_submit()
    cash.with_user(user(env, "lead")).action_approve()


def scenario_purchase_request(env, company):
    paper, toner = (find(env, "product.product", name, company) for name in (PAPER, TONER))
    pr = request(
        env,
        company,
        "staff",
        PURCHASE_REQUEST,
        subject="Perlengkapan kantor Januari (demo)",
        partner_id=find(env, "res.partner", VENDOR_B, company).id,
        product_line_ids=[
            Command.create({"product_id": paper.id, "quantity": 40}),
            Command.create({"product_id": toner.id, "quantity": 2}),
        ],
    )
    pr.action_submit()
    buyer_pr = pr.with_env(env)  # RFQs are made by purchasing (admin here); the staff has no Purchase rights
    refused(env, buyer_pr.action_create_rfq, "purchase request: no RFQ before approval")
    pr.with_user(user(env, "lead")).action_approve()
    buyer_pr.action_create_rfq()


def purchase_order(env, company, amount):
    order = env["purchase.order"].create(
        {
            "partner_id": find(env, "res.partner", VENDOR_A, company).id,
            "company_id": company.id,
            "order_line": [
                Command.create(
                    {
                        "product_id": find(env, "product.product", PAPER, company).id,
                        "product_qty": amount / 50_000,
                        "price_unit": 50_000,
                    }
                )
            ],
        }
    )
    order.button_confirm()
    return order


def scenario_purchase_orders(env, company):
    orders = {key: purchase_order(env, company, amount) for key, amount in PO_AMOUNTS.items()}
    check(orders["small"].state == "purchase" and not orders["small"].athera_approval_ids, "PO 5 M confirmed directly")
    approved = orders["approved"].athera_approval_ids
    check(
        orders["approved"].state == "to approve" and status(approved) == {login("lead"): "pending"},
        f"PO 20 M To Approve, request {approved.name} for the supervisor only (director from 50 M)",
    )
    approved.with_user(user(env, "lead")).action_approve()
    big = orders["refused"].athera_approval_ids
    check(
        status(big) == {login("lead"): "pending", login("director"): "new"},
        f"PO 60 M request {big.name}: supervisor level 1, director level 2",
    )
    big.with_user(user(env, "lead")).action_approve()
    big.with_user(user(env, "director"))._refuse(REFUSE_PO)
    return orders


def payment(env, company, amount):
    journal = env["account.journal"].search([("type", "=", "bank"), ("company_id", "=", company.id)], limit=1)
    return env["account.payment"].create(
        {
            "payment_type": "outbound",
            "partner_type": "supplier",
            "partner_id": find(env, "res.partner", VENDOR_A, company).id,
            "amount": amount,
            "journal_id": journal.id,
            "memo": f"Pembayaran demo {amount:,.0f}",
        }
    )


def scenario_payments(env, company):
    big, small = payment(env, company, PAYMENTS["big"]), payment(env, company, PAYMENTS["small"])
    check(big.athera_approval_state == "to_request", "payment 30 M needs approval")
    refused(env, big.action_post, "payment 30 M cannot be confirmed before approval")
    big.action_athera_request_approval()
    refused(env, big.action_post, "payment 30 M cannot be confirmed while waiting")
    big.athera_approval_ids.with_user(user(env, "finance")).action_approve()
    big.action_post()
    small.action_post()


def scenario(env, company, today):
    categories(env, company)
    scenario_trip(env, company, today)
    scenario_cash(env, company)
    scenario_purchase_request(env, company)
    scenario_purchase_orders(env, company)
    scenario_payments(env, company)


def verify(env, company):
    Request = env["athera.approval.request"]
    trip = Request.search([("category_id.name", "=", TRIP), ("company_id", "=", company.id)])
    check(
        trip.state == "approved" and status(trip) == {login("lead"): "approved", login("finance"): "approved"},
        f"trip {trip.name} approved by supervisor then finance",
    )
    cash = Request.search([("category_id.name", "=", CASH), ("company_id", "=", company.id)])
    check(
        cash.state == "approved" and status(cash) == {login("lead"): "approved", login("finance"): "cancel"},
        f"cash advance {cash.name} approved by the supervisor after resubmission (one approval enough)",
    )
    check(cash.attachment_count == 1, "cash advance has its document")

    pr = Request.search([("category_id.name", "=", PURCHASE_REQUEST), ("company_id", "=", company.id)])
    rfqs = pr.rfq_ids
    by_vendor = {o.partner_id.name: o for o in rfqs}
    check(
        pr.state == "approved" and set(by_vendor) == {VENDOR_A, VENDOR_B} and set(rfqs.mapped("state")) == {"draft"},
        f"purchase request {pr.name}: 2 draft RFQs, paper from its vendor, toner from the request contact",
    )
    check(
        by_vendor[VENDOR_A].order_line.product_id.name == PAPER
        and by_vendor[VENDOR_B].order_line.product_id.name == TONER
        and set(rfqs.mapped("origin")) == {pr.name},
        "RFQ lines and origin match the request",
    )
    check(
        pr.purchase_count == 2 and all(o.athera_approval_count == 1 for o in rfqs),
        "smart buttons request -> RFQs 2, RFQ -> request 1",
    )

    orders = env["purchase.order"].search(
        [("company_id", "=", company.id), ("athera_request_id", "=", False)], order="id"
    )
    by_amount = {o.amount_total: o for o in orders}
    check(sorted(by_amount) == sorted(PO_AMOUNTS.values()), "4 demo purchase orders, no tax")
    small = by_amount[PO_AMOUNTS["small"]]
    check(small.state == "purchase" and not small.athera_approval_ids, "PO 5 M confirmed without approval")
    approved = by_amount[PO_AMOUNTS["approved"]]
    check(
        approved.state == "purchase" and approved.athera_approved_request_id.state == "approved",
        f"PO {approved.name} 20 M confirmed through {approved.athera_approved_request_id.name}",
    )
    big = by_amount[PO_AMOUNTS["refused"]]
    big_request = big.athera_approval_ids
    check(
        big.state == "to approve"
        and big_request.state == "refused"
        and big_request.refuse_reason == REFUSE_PO
        and status(big_request) == {login("lead"): "approved", login("director"): "refused"},
        f"PO {big.name} 60 M stays To Approve: refused by the director",
    )
    check(any(REFUSE_PO in (m.body or "") for m in big.message_ids), "PO 60 M chatter shows the refusal reason")
    waiting = by_amount[PO_AMOUNTS["waiting"]]
    waiting_request = waiting.athera_approval_ids
    check(
        waiting.state == "to approve"
        and waiting_request.state == "pending"
        and todo(waiting_request) == {login("lead")},
        f"PO {waiting.name} 15 M waiting: activity for the supervisor",
    )
    check(
        waiting_request.with_user(user(env, "lead")).search_count([("id", "=", waiting_request.id)]) == 1
        and not waiting_request.with_user(user(env, "staff")).search_count([("id", "=", waiting_request.id)]),
        "record rules: supervisor sees the PO request, staff does not",
    )
    lead_category = waiting_request.category_id.with_user(user(env, "lead"))
    check(lead_category.to_review_count == 1, "supervisor's dashboard card: 1 to approve")

    payments = env["account.payment"].search(
        [("company_id", "=", company.id), ("payment_type", "=", "outbound")], order="amount desc"
    )
    big_pay, small_pay = payments
    check(
        big_pay.amount == PAYMENTS["big"]
        and big_pay.state != "draft"
        and big_pay.athera_approval_state == "approved"
        and big_pay.athera_approval_ids.payment_id == big_pay,
        f"payment {big_pay.name} 30 M confirmed after approval {big_pay.athera_approval_ids.name}",
    )
    check(
        small_pay.amount == PAYMENTS["small"]
        and small_pay.state != "draft"
        and small_pay.athera_approval_state == "none",
        f"payment {small_pay.name} 10 M confirmed without approval",
    )

    references = Request.search([("company_id", "=", company.id)]).mapped("name")
    check(
        all(r.split("/")[0] in ("PD", "KB", "PP", "APO", "APB") for r in references) and len(references) == 7,
        f"7 requests, references per type: {', '.join(sorted(references))}",
    )
    env["athera.approval.overview"].with_context(allowed_company_ids=[company.id]).action_open()
    overview = env["athera.approval.overview"].search([("company_id", "=", company.id)])
    [figures] = overview.overview_figures()
    pending = Request.search_count([("company_id", "=", company.id), ("state", "=", "pending")])
    check(
        figures["pending_count"] == pending == 1,
        f"overview: waiting {figures['pending_count']}, approved this month {figures['approved_month']}, "
        f"refused this month {figures['refused_month']}, avg days {figures['avg_days']:.2f}",
    )
    for view in ("list", "form", "kanban", "calendar", "pivot", "graph", "search"):
        Request.get_view(view_type=view)
    check(True, "request views load (list, form, kanban, calendar, pivot, graph, search)")


def main(env):
    admin = env.ref("base.user_admin")
    env = env(user=admin)
    for name in (
        "l10n_id",
        "purchase",
        "hr",
        "athera_approvals",
        "athera_approvals_purchase",
        "athera_approvals_account",
        "athera_approvals_hr",
    ):
        module = env["ir.module.module"].sudo().search([("name", "=", name)])
        check(module.state == "installed", f"module {name} installed")
    today = fields.Date.context_today(env["res.users"])
    company = env["res.company"].search([("name", "=", COMPANY)], limit=1)
    created = not company
    if created:
        company = setup(env(su=True))
    env = env(context=dict(env.context, allowed_company_ids=[company.id]))
    if created:
        scenario(env, company, today)
    verify(env, company)
    env.cr.commit()
    print(f"DEMO ok company {company.name} (id {company.id}){' created' if created else ''}")


main(env)  # noqa: F821 - `env` is provided by odoo shell
