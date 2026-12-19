# Budget demo scenario (erp-product Phase 5 step A6.3, docs/PHASE5.md), for `odoo shell`:
#
#   odoo shell -d <db> --no-http < scripts/demo/budget.py
#
# Needs: l10n_id, athera_l10n_id_reports, athera_budget installed.
# Creates the fictitious PKP company "Agensi Demo Athera" once (existing companies are not touched), with the
# analytic plan "Departemen (demo)" (Pemasaran, Operasional) and a 12-month budget ending this month:
# - advertising for Pemasaran filled by the wizard *Fill Monthly Lines* (24,000,000 -> 12 x 2,000,000);
# - sales revenue for the last three months (3 x 10,000,000, account only);
# - one analytic-only line for Operasional over the whole period (6,000,000).
# Actuals: posted bills and invoices (a bill without analytic and a draft bill do not count). Last month's
# advertising and last month's revenue end up off plan; a revision raises last month's advertising plan.
# Then checks every step and prints "CHECK ok ..." lines. Run it again to re-check only.
import calendar
from datetime import date

from odoo import Command, fields
from odoo.exceptions import UserError

COMPANY = "Agensi Demo Athera"
CUSTOMER = "PT Klien Kampanye (demo)"
VENDOR = "PT Media Iklan Contoh (demo)"
PLAN = "Departemen (demo)"
MARKETING, OPERATIONS = "Pemasaran", "Operasional"
BUDGET = "Anggaran 12 bulan (demo)"
ADVERTISING, FLIGHTS, SUPPLIES, SALES = "66110250", "66110210", "66110000", "41000010"  # l10n_id chart codes
ADVERTISING_YEAR, REVENUE_MONTH, OPERATIONS_YEAR = 24_000_000, 10_000_000, 6_000_000
REVENUE = {-2: 12_000_000, -1: 8_000_000, 0: 5_000_000}  # month offset -> invoiced
REVISED_ADVERTISING = 3_000_000  # last month's advertising plan in Rev 1 (was 2,000,000)


def check(ok, message):
    if not ok:
        raise AssertionError(message)
    print(f"CHECK ok {message}")


def find(env, model, name, company):
    return env[model].search([("name", "=", name), ("company_id", "=", company.id)], limit=1)


def month_start(today, delta):
    index = today.year * 12 + today.month - 1 + delta
    return date(index // 12, index % 12 + 1, 1)


def month_end(day):
    return day.replace(day=calendar.monthrange(day.year, day.month)[1])


def account(env, company, code):
    return env["account.account"].with_company(company).search([("code", "=", code)], limit=1)


def setup(env):
    idr = env.ref("base.IDR")
    idr.active = True
    company = env["res.company"].create(
        {
            "name": COMPANY,
            "country_id": env.ref("base.id").id,
            "currency_id": idr.id,
            "street": "Jl. Contoh Agensi No. 8 (fiktif)",
            "city": "Jakarta",
            "phone": "021000008",
            "vat": "0000000000000008",  # fictitious NPWP (16 digits)
        }
    )
    env.user.company_ids |= company
    env = env(context=dict(env.context, allowed_company_ids=[company.id]))
    env["account.chart.template"].try_loading("id", company=company, install_demo=False)
    for name in (CUSTOMER, VENDOR):
        env["res.partner"].create(
            {"name": name, "company_id": company.id, "is_company": True, "country_id": env.ref("base.id").id}
        )
    plan = env["account.analytic.plan"].create({"name": PLAN})
    for name in (MARKETING, OPERATIONS):
        env["account.analytic.account"].create({"name": name, "plan_id": plan.id, "company_id": company.id})
    return company


def document(env, company, move_type, partner, day, label, code, amount, analytic=None, post=True):
    tax = company.account_sale_tax_id if move_type == "out_invoice" else company.account_purchase_tax_id
    move = env["account.move"].create(
        {
            "move_type": move_type,
            "partner_id": find(env, "res.partner", partner, company).id,
            "invoice_date": day,
            "date": day,
            "ref": f"Demo anggaran {label}",
            "invoice_line_ids": [
                Command.create(
                    {
                        "name": label,
                        "account_id": account(env, company, code).id,
                        "quantity": 1,
                        "price_unit": amount,
                        "tax_ids": [Command.set(tax.ids)],
                        "analytic_distribution": {str(analytic.id): 100} if analytic else False,
                    }
                )
            ],
        }
    )
    if post:
        move.action_post()
    return move


def scenario(env, company, today):
    marketing = find(env, "account.analytic.account", MARKETING, company)
    operations = find(env, "account.analytic.account", OPERATIONS, company)
    budget = env["athera.budget"].create(
        {"name": BUDGET, "date_from": month_start(today, -11), "date_to": month_end(today)}
    )
    action = budget.action_generate()
    wizard = (
        env[action["res_model"]]
        .with_context(action["context"])
        .create(
            {
                "account_ids": [Command.set(account(env, company, ADVERTISING).ids)],
                "analytic_account_ids": [Command.set(marketing.ids)],
                "amount": ADVERTISING_YEAR,
            }
        )
    )
    wizard.action_generate()
    sales = account(env, company, SALES)
    env["athera.budget.line"].create(
        [
            {
                "budget_id": budget.id,
                "account_id": sales.id,
                "date_from": month_start(today, delta),
                "date_to": month_end(month_start(today, delta)),
                "planned_amount": REVENUE_MONTH,
            }
            for delta in REVENUE
        ]
        + [{"budget_id": budget.id, "analytic_account_id": operations.id, "planned_amount": OPERATIONS_YEAR}]
    )
    budget.action_approve()

    last, this = month_start(today, -1), month_start(today, 0)
    bills = [
        (last.replace(day=5), "Iklan media sosial", ADVERTISING, 3_000_000, marketing, True),
        (this, "Iklan baliho", ADVERTISING, 1_500_000, marketing, True),
        (last.replace(day=6), "Iklan tanpa analitik", ADVERTISING, 500_000, None, True),
        (this, "Iklan draf", ADVERTISING, 4_000_000, marketing, False),
        (month_start(today, -3).replace(day=12), "Tiket pesawat", FLIGHTS, 2_000_000, operations, True),
        (last.replace(day=20), "Alat tulis kantor", SUPPLIES, 750_000, operations, True),
    ]
    for day, label, code, amount, analytic, post in bills:
        document(env, company, "in_invoice", VENDOR, day, label, code, amount, analytic, post)
    for delta, amount in REVENUE.items():
        document(env, company, "out_invoice", CUSTOMER, month_start(today, delta), "Jasa kampanye", SALES, amount)
    budget.action_refresh_actual()

    action = budget.action_revise()
    revision = env["athera.budget"].browse(action["res_id"])
    revision.line_ids.filtered(
        lambda line: line.analytic_account_id == marketing and line.date_from == last
    ).planned_amount = REVISED_ADVERTISING
    revision.action_approve()


def verify(env, company, today):
    currency = company.currency_id
    marketing = find(env, "account.analytic.account", MARKETING, company)
    operations = find(env, "account.analytic.account", OPERATIONS, company)
    budgets = env["athera.budget"].search([("company_id", "=", company.id)])
    original = budgets.filtered(lambda b: b.name == BUDGET)
    revision = budgets.filtered(lambda b: b.origin_id == original)
    check(len(budgets) == 2, f"budgets: {', '.join(budgets.mapped('name'))}")
    env["athera.budget"]._refresh_open()
    last, this = month_start(today, -1), month_start(today, 0)

    advertising = original.line_ids.filtered(lambda line: line.analytic_account_id == marketing)
    check(
        len(advertising) == 12
        and set(advertising.mapped("planned_amount")) == {ADVERTISING_YEAR / 12}
        and advertising.account_id == account(env, company, ADVERTISING),
        f"wizard: {len(advertising)} monthly lines x {ADVERTISING_YEAR / 12:,.0f} advertising / {MARKETING}",
    )
    check(
        original.state == "revised" and revision.state == "open" and revision.name == f"{BUDGET} Rev 1",
        f"'{original.name}' {original.state} -> '{revision.name}' {revision.state}",
    )
    check(
        original.revision_count == 1 and len(revision.line_ids) == len(original.line_ids) == 16,
        f"revision smart button {original.revision_count}, both budgets {len(revision.line_ids)} lines",
    )

    def line(budget, target, month):
        return budget.line_ids.filtered(
            lambda rec: (rec.analytic_account_id or rec.account_id) == target and rec.date_from == month
        )

    sales = account(env, company, SALES)
    ad_last, ad_this = line(revision, marketing, last), line(revision, marketing, this)
    check(
        ad_last.actual_amount == 3_000_000,
        f"advertising {last:%m/%Y}: actual {ad_last.actual_amount:,.0f} (bill without analytic 500,000 not counted)",
    )
    check(
        ad_this.actual_amount == 1_500_000 and not ad_this.overspent,
        f"advertising {this:%m/%Y}: actual {ad_this.actual_amount:,.0f} of {ad_this.planned_amount:,.0f}"
        " (draft bill 4,000,000 not counted)",
    )
    old_ad_last = line(original, marketing, last)
    check(
        old_ad_last.overspent and old_ad_last.variance == -1_000_000,
        f"original plan {old_ad_last.planned_amount:,.0f}: overspent, variance {old_ad_last.variance:,.0f}",
    )
    check(
        ad_last.planned_amount == REVISED_ADVERTISING and not ad_last.overspent and ad_last.achievement == 100,
        f"Rev 1 plan {ad_last.planned_amount:,.0f}: achievement {ad_last.achievement:.0f} %, not overspent",
    )
    for delta, amount in REVENUE.items():
        rec = line(revision, sales, month_start(today, delta))
        expected = delta == -1  # below plan and the month has ended
        check(
            rec.line_type == "revenue" and rec.actual_amount == amount and rec.overspent == expected,
            f"revenue {rec.date_from:%m/%Y}: actual {rec.actual_amount:,.0f} of {rec.planned_amount:,.0f}"
            f" ({rec.achievement:.0f} %){' -> below plan' if expected else ''}",
        )
    ops = revision.line_ids.filtered(lambda rec: rec.analytic_account_id == operations)
    days = (ops.date_to - ops.date_from).days + 1
    elapsed = min((today - ops.date_from).days + 1, days)
    check(
        ops.line_type == "expense"
        and ops.actual_amount == 2_750_000
        and ops.theoretical_amount == currency.round(OPERATIONS_YEAR * elapsed / days),
        f"{OPERATIONS} (analytic only, any account): actual {ops.actual_amount:,.0f},"
        f" theoretical {ops.theoretical_amount:,.0f} ({elapsed}/{days} days)",
    )
    check(
        revision.overspent_count == 1 and original.overspent_count == 2,
        f"overspent lines: Rev 1 {revision.overspent_count}, original {original.overspent_count}",
    )
    check(
        revision.planned_amount == ADVERTISING_YEAR + 1_000_000 + 3 * REVENUE_MONTH + OPERATIONS_YEAR,
        f"Rev 1 planned {revision.planned_amount:,.0f}, actual {revision.actual_amount:,.0f},"
        f" achievement {revision.achievement:.0f} %",
    )

    drill = ad_last.action_open_actual()
    items = env[drill["res_model"]].search(drill["domain"])
    check(
        drill["res_model"] == "account.analytic.line" and -sum(items.mapped("amount")) == ad_last.actual_amount,
        f"drill-down: {len(items)} analytic line(s) = {-sum(items.mapped('amount')):,.0f}",
    )
    drill = line(revision, sales, last).action_open_actual()
    items = env[drill["res_model"]].search(drill["domain"])
    check(
        drill["res_model"] == "account.move.line" and -sum(items.mapped("balance")) == REVENUE[-1],
        f"drill-down revenue: {len(items)} journal item(s) = {-sum(items.mapped('balance')):,.0f}",
    )
    check(
        marketing.athera_budget_line_count == 24 and operations.athera_budget_line_count == 2,
        f"analytic smart buttons: {MARKETING} {marketing.athera_budget_line_count},"
        f" {OPERATIONS} {operations.athera_budget_line_count}",
    )
    try:
        with env.cr.savepoint():
            ad_this.planned_amount = 9_000_000
        locked = False
    except UserError:
        locked = True
    check(locked, "approved budget: lines locked (revise to change the plan)")

    overview = env["athera.budget.overview"]
    overview.action_open()
    figures = overview.search([("company_id", "=", company.id)]).overview_figures()[0]
    check(
        figures["open_count"] == 1 and figures["draft_count"] == 0 and figures["overspent_count"] == 1,
        f"overview: approved {figures['open_count']}, planned this fiscal year {figures['planned_year']:,.0f},"
        f" actual {figures['actual_year']:,.0f} ({figures['used_percent']:.1f} %),"
        f" overspent {figures['overspent_count']}",
    )
    for model, types in (
        ("athera.budget", ("list", "form", "kanban", "search", "pivot", "graph")),
        ("athera.budget.line", ("list", "form", "search", "pivot", "graph")),
        ("athera.budget.overview", ("kanban",)),
    ):
        env[model].get_views([(False, view_type) for view_type in types])
        check(True, f"{model}: views {', '.join(types)} load")

    report = env["athera.l10n.id.report"]
    bs = report.balance_sheet(str(today), company.id)
    total_assets, liab_equity = bs["totals"]["total_assets"][0], bs["totals"]["total_liabilities_equity"][0]
    check(currency.compare_amounts(total_assets, liab_equity) == 0, f"neraca balanced {total_assets:,.0f}")
    start = date(today.year, 1, 1)
    pl = report.profit_loss(str(start), str(today), company.id)
    check(True, f"laba rugi {start}..{today}: net {pl['totals']['net_profit'][0]:,.0f}")


def main(env):
    admin = env.ref("base.user_admin")
    env = env(user=admin)
    for name in ("l10n_id", "athera_l10n_id_reports", "athera_budget"):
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
    verify(env, company, today)
    env.cr.commit()
    print(f"DEMO ok company {company.name} (id {company.id}){' created' if created else ''}")


main(env)  # noqa: F821 - `env` is provided by odoo shell
