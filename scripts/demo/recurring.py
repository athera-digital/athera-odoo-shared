# Subscriptions demo scenario (erp-product Phase 5 step B4.3, docs/PHASE5.md), for `odoo shell`:
#
#   odoo shell -d <db> --no-http < scripts/demo/recurring.py
#
# Needs: l10n_id, athera_l10n_id_reports, athera_sale_recurring installed.
# Creates the fictitious PKP company "Layanan Demo Athera" once (existing companies are not touched): an IT service
# shop selling a monthly maintenance package (1,500,000 / month, 15,000,000 / year), cloud backup (250,000 / month)
# and a one-off installation fee (2,000,000). Plans: monthly prepaid, yearly prepaid with a 1-year term and manual
# renewal (quotation 30 days before the end), monthly postpaid. Six customers, dated relative to today:
# - A monthly since 3 months ago: confirm catches up 4 period invoices, the installation fee on the first one;
# - B yearly, ends in 19 days: the daily job creates the renewal quotation;
# - C monthly since 2 months and 10 days ago, upsell today (+2 backup) -> one prorated invoice;
# - D monthly, scheduled to close on the 10th of last month ("Too Expensive"); the daily job closes it -> churn;
# - E monthly postpaid since the 1st of last month -> last month invoiced on its last day;
# - F monthly since 1 month ago, paused.
# Invoices are posted, never e-mailed. Then checks every step and prints "CHECK ok ..." lines. Run it again to
# re-check only.
from datetime import timedelta

from dateutil.relativedelta import relativedelta

from odoo import Command, fields

COMPANY = "Layanan Demo Athera"
MAINTENANCE, BACKUP, INSTALL = "Paket Maintenance IT (demo)", "Backup Cloud (demo)", "Biaya Instalasi (demo)"
MONTHLY, YEARLY, POSTPAID = "Bulanan (demo)", "Tahunan (demo)", "Bulanan pascabayar (demo)"
CUSTOMERS = {key: f"PT Pelanggan {key} (demo)" for key in "ABCDEF"}
MAINTENANCE_MONTH, MAINTENANCE_YEAR, BACKUP_MONTH, INSTALL_FEE = 1_500_000, 15_000_000, 250_000, 2_000_000


def check(ok, message):
    if not ok:
        raise AssertionError(message)
    print(f"CHECK ok {message}")


def find(env, model, name, company):
    return env[model].search([("name", "=", name), ("company_id", "=", company.id)], limit=1)


def setup(env):
    idr = env.ref("base.IDR")
    idr.active = True
    company = env["res.company"].create(
        {
            "name": COMPANY,
            "country_id": env.ref("base.id").id,
            "currency_id": idr.id,
            "street": "Jl. Contoh Layanan No. 9 (fiktif)",
            "city": "Bandung",
            "phone": "022000009",
            "vat": "0000000000000009",  # fictitious NPWP (16 digits)
            "tz": "Asia/Jakarta",
        }
    )
    env.user.company_ids |= company
    env = env(context=dict(env.context, allowed_company_ids=[company.id]))
    env["account.chart.template"].try_loading("id", company=company, install_demo=False)
    for name in CUSTOMERS.values():
        env["res.partner"].create(
            {"name": name, "company_id": company.id, "is_company": True, "country_id": env.ref("base.id").id}
        )
    Plan = env["athera.recurring.plan"]
    monthly = Plan.create({"name": MONTHLY, "company_id": company.id, "invoice_mode": "post", "portal_closable": True})
    yearly = Plan.create(
        {
            "name": YEARLY,
            "company_id": company.id,
            "unit": "year",
            "invoice_mode": "post",
            "min_periods": 1,
            "renewal": "manual",
            "renewal_notice_days": 30,
        }
    )
    Plan.create({"name": POSTPAID, "company_id": company.id, "invoice_mode": "post", "invoice_timing": "postpaid"})
    taxes = company.account_sale_tax_id
    Product = env["product.template"]
    Product.create(
        {
            "name": MAINTENANCE,
            "company_id": company.id,
            "type": "service",
            "list_price": MAINTENANCE_MONTH,
            "athera_recurring": True,
            "taxes_id": [Command.set(taxes.ids)],
            "athera_recurring_price_ids": [
                Command.create({"plan_id": monthly.id, "price": MAINTENANCE_MONTH, "currency_id": idr.id}),
                Command.create({"plan_id": yearly.id, "price": MAINTENANCE_YEAR, "currency_id": idr.id}),
            ],
        }
    )
    Product.create(
        {
            "name": BACKUP,
            "company_id": company.id,
            "type": "service",
            "list_price": BACKUP_MONTH,
            "athera_recurring": True,
            "taxes_id": [Command.set(taxes.ids)],
        }
    )
    Product.create(
        {
            "name": INSTALL,
            "company_id": company.id,
            "type": "service",
            "list_price": INSTALL_FEE,
            "taxes_id": [Command.set(taxes.ids)],
        }
    )
    return company


def product(env, company, name):
    return find(env, "product.template", name, company).product_variant_id


def subscription(env, company, key, plan, start, lines, **extra):
    order = env["sale.order"].create(
        {
            **extra,
            "partner_id": find(env, "res.partner", CUSTOMERS[key], company).id,
            "company_id": company.id,
            "athera_plan_id": find(env, "athera.recurring.plan", plan, company).id,
            "athera_start_date": start,
            "client_order_ref": f"Langganan {key} (demo)",
            "order_line": [
                Command.create({"product_id": product(env, company, name).id, "product_uom_qty": qty})
                for name, qty in lines
            ],
        }
    )
    order.action_confirm()
    return order


def scenario(env, company, today):
    month_start = today.replace(day=1)
    last_month = month_start - relativedelta(months=1)
    subscription(env, company, "A", MONTHLY, today - relativedelta(months=3), [(MAINTENANCE, 1), (INSTALL, 1)])
    subscription(env, company, "B", YEARLY, today - relativedelta(years=1) + timedelta(days=20), [(MAINTENANCE, 1)])
    c = subscription(env, company, "C", MONTHLY, today - relativedelta(months=2, days=10), [(MAINTENANCE, 1)])
    # D was told to stop on the 10th of last month: a scheduled close, so the catch-up stops there too.
    subscription(
        env,
        company,
        "D",
        MONTHLY,
        today - relativedelta(months=5),
        [(MAINTENANCE, 1)],
        athera_close_date=last_month.replace(day=10),
        athera_close_reason_id=env.ref("athera_sale_recurring.close_reason_price").id,
        athera_close_note="Anggaran dipotong",
    )
    subscription(env, company, "E", POSTPAID, last_month, [(MAINTENANCE, 1)])
    f = subscription(env, company, "F", MONTHLY, today - relativedelta(months=1), [(MAINTENANCE, 1)])

    change = env["sale.order"].browse(c.action_athera_change()["res_id"])
    change.order_line = [Command.create({"product_id": product(env, company, BACKUP).id, "product_uom_qty": 2})]
    change.action_confirm()
    f.action_athera_pause()
    env["sale.order"]._cron_athera_recurring()


def verify(env, company, today):
    subs = {
        key: env["sale.order"].search(
            [("client_order_ref", "=", f"Langganan {key} (demo)"), ("company_id", "=", company.id)], limit=1
        )
        for key in CUSTOMERS
    }
    a, b, c, d, e, f = (subs[key] for key in "ABCDEF")

    def invoices(order):
        return env["account.move"].search(
            [("athera_subscription_id", "=", order.id), ("move_type", "=", "out_invoice")], order="invoice_date, id"
        )

    def periods(order):
        return env["account.move.line"].search(
            [("athera_subscription_id", "=", order.id), ("athera_period_start", "!=", False)],
            order="athera_period_start",
        )

    install = product(env, company, INSTALL)
    a_invoices = invoices(a)
    check(
        len(a_invoices) == 4 and set(a_invoices.mapped("state")) == {"posted"},
        f"A: confirm caught up {len(a_invoices)} posted period invoices ({', '.join(a_invoices.mapped('name'))})",
    )
    check(
        install in a_invoices[0].invoice_line_ids.product_id
        and not (a_invoices[1:].invoice_line_ids.product_id & install),
        f"A: installation fee {INSTALL_FEE:,.0f} on the first invoice only",
    )
    first = periods(a)[0]
    check(
        first.athera_period_start == a.athera_start_date
        and first.name.startswith(MAINTENANCE)
        and (" s.d. " in first.name or " to " in first.name),
        f"A: period line '{first.name}'",
    )
    check(
        first.tax_ids == company.account_sale_tax_id and a_invoices[1].amount_tax > 0,
        f"A: PPN from the product ({first.tax_ids.name}), tax {a_invoices[1].amount_tax:,.0f} on a period invoice",
    )
    check(
        a.athera_next_invoice_date > today and a.athera_mrr == MAINTENANCE_MONTH,
        f"A: next invoice {a.athera_next_invoice_date}, MRR {a.athera_mrr:,.0f}",
    )
    renewal = b.athera_change_order_ids.filtered(lambda o: o.athera_change_type == "renewal")
    check(
        len(invoices(b)) == 1
        and b.athera_mrr == MAINTENANCE_YEAR / 12
        and b.athera_end_date == today + timedelta(days=19),
        f"B: yearly {MAINTENANCE_YEAR:,.0f} invoiced once, MRR {b.athera_mrr:,.0f}, ends {b.athera_end_date}",
    )
    check(
        len(renewal) == 1
        and renewal.state in ("draft", "sent")
        and renewal.athera_start_date == b.athera_end_date + timedelta(days=1),
        f"B: renewal quotation {renewal.name} starts {renewal.athera_start_date} (30 days notice)",
    )
    start, end = c._athera_current_period(today)
    days, total = (end - today).days + 1, (end - start).days + 1
    prorated = invoices(c)[-1].invoice_line_ids.filtered(lambda line: line.display_type == "product")
    check(
        prorated.quantity == 2
        and company.currency_id.compare_amounts(prorated.price_unit, BACKUP_MONTH * days / total) == 0,
        f"C: upsell +2 backup, prorated {days}/{total} days at {prorated.price_unit:,.0f} each"
        f" ({prorated.move_id.name})",
    )
    check(
        c.athera_mrr == MAINTENANCE_MONTH + 2 * BACKUP_MONTH
        and c.athera_log_ids.sorted(lambda log: (log.date, log.id))[-1].event == "expansion",
        f"C: MRR {c.athera_mrr:,.0f}, last log 'expansion'",
    )
    last_month = today.replace(day=1) - relativedelta(months=1)
    check(
        d.athera_state == "closed"
        and d.athera_close_date == last_month.replace(day=10)
        and d.athera_close_reason_id == env.ref("athera_sale_recurring.close_reason_price"),
        f"D: closed {d.athera_close_date} ({d.athera_close_reason_id.name})",
    )
    check(
        not invoices(d).filtered(
            lambda m: m.invoice_line_ids.filtered(
                lambda line: line.athera_period_start and line.athera_period_start > d.athera_close_date
            )
        ),
        f"D: no period after the close date ({len(invoices(d))} invoices)",
    )
    e_periods = periods(e)
    check(
        len(e_periods) == 1
        and e_periods.athera_period_start == last_month
        and e_periods.move_id.invoice_date == today.replace(day=1) - timedelta(days=1),
        f"E: postpaid, {last_month:%m/%Y} invoiced on {e_periods.move_id.invoice_date}",
    )
    check(
        f.athera_state == "paused" and len(invoices(f)) == 2,
        f"F: paused after {len(invoices(f))} invoices, MRR kept {f.athera_mrr:,.0f}",
    )
    check(
        a._athera_portal_can_close() and a._athera_portal_close_date() == a._athera_current_period(today)[1],
        f"A: portal close allowed, at period end {a._athera_portal_close_date()}",
    )

    env.flush_all()
    running = MAINTENANCE_MONTH + MAINTENANCE_YEAR / 12 + MAINTENANCE_MONTH + 2 * BACKUP_MONTH + 2 * MAINTENANCE_MONTH
    months = env["athera.recurring.month"].search([("company_id", "=", company.id)], order="month")
    this, prev = months[-1], months.filtered(lambda m: m.month == last_month)
    check(
        company.currency_id.compare_amounts(this.closing_mrr, running) == 0,
        f"MRR report: closing this month {this.closing_mrr:,.0f}",
    )
    check(
        prev.churn_mrr == -MAINTENANCE_MONTH and prev.churn_rate > 0,
        f"MRR report {last_month:%m/%Y}: churn {prev.churn_mrr:,.0f}, churn rate {prev.churn_rate:.1f} %",
    )
    cohort = env["athera.recurring.cohort"].search([("company_id", "=", company.id)])
    check(
        len(cohort.order_id) == 6 and len(cohort.filtered(lambda row: row.order_id == d)) == 5,
        f"retention: {len(cohort)} subscription-months, D active 5 months",
    )
    overview = env["athera.recurring.overview"]
    overview.action_open()
    figures = overview.search([("company_id", "=", company.id)]).overview_figures()[0]
    check(
        figures["active_count"] == 5
        and company.currency_id.compare_amounts(figures["mrr"], running) == 0
        and figures["renewal_count"] == 1
        and figures["unpaid_count"] == 5,
        f"overview: active {figures['active_count']}, MRR {figures['mrr']:,.0f}, ARR {figures['arr']:,.0f},"
        f" renewals 30 days {figures['renewal_count']}, unpaid {figures['unpaid_count']},"
        f" churn last month {figures['churn_rate_last_month']:.1f} %",
    )
    partner = a.partner_id
    check(partner.athera_subscription_count == 1, f"customer A smart button: {partner.athera_subscription_count}")
    for model, types in (
        ("sale.order", ("list", "form", "kanban", "search", "pivot", "graph")),
        ("athera.recurring.plan", ("list", "form", "search")),
        ("athera.recurring.log", ("list", "search", "pivot", "graph")),
        ("athera.recurring.month", ("list", "graph", "search")),
        ("athera.recurring.cohort", ("pivot", "search")),
        ("athera.recurring.overview", ("kanban",)),
    ):
        env[model].get_views([(False, view_type) for view_type in types])
        check(True, f"{model}: views {', '.join(types)} load")

    report = env["athera.l10n.id.report"]
    bs = report.balance_sheet(str(today), company.id)
    total_assets, liab_equity = bs["totals"]["total_assets"][0], bs["totals"]["total_liabilities_equity"][0]
    check(company.currency_id.compare_amounts(total_assets, liab_equity) == 0, f"neraca balanced {total_assets:,.0f}")


def main(env):
    admin = env.ref("base.user_admin")
    env = env(user=admin, context=dict(env.context, tz="Asia/Jakarta"))
    for name in ("l10n_id", "athera_l10n_id_reports", "athera_sale_recurring"):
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
    else:  # the scenario is dated relative to the day it ran
        today = fields.Date.context_today(env["res.users"], company.create_date)
    verify(env, company, today)
    env.cr.commit()
    print(f"DEMO ok company {company.name} (id {company.id}){' created' if created else ''}")


main(env)  # noqa: F821 - `env` is provided by odoo shell
