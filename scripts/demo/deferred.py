# Deferred revenue / expense demo scenario (erp-product Phase 5 step A5b.3, docs/PHASE5.md), for `odoo shell`:
#
#   odoo shell -d <db> --no-http < scripts/demo/deferred.py
#
# Needs: l10n_id, athera_l10n_id_reports, athera_account_deferred installed.
# Creates the fictitious PKP company "Konsultan Demo Athera" once (existing companies are not touched); loading the
# l10n_id chart fills the deferral settings (Pendapatan Diterima Dimuka / Biaya Dibayar Dimuka / misc journal):
# - a customer invoice 11 months ago: yearly maintenance contract (12 months, + PPN, analytic "Proyek Demo") ->
#   deferred revenue, months up to last month recognised by the cron;
# - a vendor bill 5 months ago: office rent paid for 24 months -> prepaid expense, 5 months recognised;
# - a customer invoice this month for a 6-month retainer starting next month -> reset to draft (deferral cancelled,
#   entry reversed) and posted again (new deferral, nothing due yet);
# - a customer invoice this month for a training inside this month -> no deferral.
# Then checks every step and prints "CHECK ok ..." lines. Run it again to re-check only.
import calendar
from datetime import date

from odoo import Command, fields

COMPANY = "Konsultan Demo Athera"
CUSTOMER = "PT Klien Contoh (demo)"
LANDLORD = "PT Gedung Kantor Contoh (demo)"
CONTRACT, RENT, RETAINER, TRAINING = (
    "Kontrak pemeliharaan sistem 12 bulan (demo)",
    "Sewa kantor 24 bulan (demo)",
    "Retainer konsultasi 6 bulan (demo)",
    "Pelatihan pengguna (demo)",
)
CONTRACT_AMOUNT, RENT_AMOUNT, RETAINER_AMOUNT, TRAINING_AMOUNT = 12_000_000, 24_000_000, 9_000_000, 2_500_000
DEFERRED_REVENUE, DEFERRED_EXPENSE = "28110030", "11210040"  # from the l10n_id chart template, not set by this script


def check(ok, message):
    if not ok:
        raise AssertionError(message)
    print(f"CHECK ok {message}")


def find(env, model, name, company):
    return env[model].search([("name", "=", name), ("company_id", "=", company.id)], limit=1)


def balance(env, company, accounts, moves=None):
    domain = [("company_id", "=", company.id), ("account_id", "in", accounts.ids), ("parent_state", "=", "posted")]
    if moves is not None:
        domain.append(("move_id", "in", moves.ids))
    return sum(env["account.move.line"].search(domain).mapped("balance"))


def month_start(today, delta):
    index = today.year * 12 + today.month - 1 + delta
    return date(index // 12, index % 12 + 1, 1)


def month_end(day):
    return day.replace(day=calendar.monthrange(day.year, day.month)[1])


def setup(env):
    idr = env.ref("base.IDR")
    idr.active = True
    company = env["res.company"].create(
        {
            "name": COMPANY,
            "country_id": env.ref("base.id").id,
            "currency_id": idr.id,
            "street": "Jl. Contoh Konsultan No. 7 (fiktif)",
            "city": "Bandung",
            "phone": "022000007",
            "vat": "0000000000000007",  # fictitious NPWP (16 digits)
        }
    )
    env.user.company_ids |= company
    env = env(context=dict(env.context, allowed_company_ids=[company.id]))
    env["account.chart.template"].try_loading("id", company=company, install_demo=False)
    for name in (CUSTOMER, LANDLORD):
        env["res.partner"].create(
            {"name": name, "company_id": company.id, "is_company": True, "country_id": env.ref("base.id").id}
        )
    plan = env["account.analytic.plan"].create({"name": "Proyek (demo)"})
    env["account.analytic.account"].create({"name": "Proyek Demo", "plan_id": plan.id, "company_id": company.id})
    return company


def document(env, company, move_type, partner, day, label, amount, start, end, taxed=True, analytic=None):
    tax = company.account_sale_tax_id if move_type == "out_invoice" else company.account_purchase_tax_id
    move = env["account.move"].create(
        {
            "move_type": move_type,
            "partner_id": find(env, "res.partner", partner, company).id,
            "invoice_date": day,
            "date": day,
            "ref": f"Demo penangguhan {label}",
            "invoice_line_ids": [
                Command.create(
                    {
                        "name": label,
                        "quantity": 1,
                        "price_unit": amount,
                        "tax_ids": [Command.set(tax.ids if taxed else [])],
                        "athera_deferred_start_date": start,
                        "athera_deferred_end_date": end,
                        "analytic_distribution": {str(analytic.id): 100} if analytic else False,
                    }
                )
            ],
        }
    )
    move.action_post()
    return move


def scenario(env, company, today):
    analytic = env["account.analytic.account"].search(
        [("name", "=", "Proyek Demo"), ("company_id", "=", company.id)], limit=1
    )
    first = month_start(today, -11)
    document(
        env, company, "out_invoice", CUSTOMER, first.replace(day=10), CONTRACT, CONTRACT_AMOUNT,
        first, month_end(month_start(today, 0)), analytic=analytic,
    )  # fmt: skip
    rent_start = month_start(today, -5)
    document(
        env, company, "in_invoice", LANDLORD, rent_start.replace(day=3), RENT, RENT_AMOUNT,
        rent_start, month_end(month_start(today, 18)), taxed=False,
    )  # fmt: skip
    retainer = document(
        env, company, "out_invoice", CUSTOMER, today.replace(day=1), RETAINER, RETAINER_AMOUNT,
        month_start(today, 1), month_end(month_start(today, 6)),
    )  # fmt: skip
    retainer.button_draft()
    retainer.action_post()
    document(
        env, company, "out_invoice", CUSTOMER, today.replace(day=1), TRAINING, TRAINING_AMOUNT,
        today.replace(day=1), today.replace(day=1),
    )  # fmt: skip
    env["athera.deferral"]._cron_recognize_due()


def verify(env, company, today):
    currency = company.currency_id
    accounts = env["account.account"].with_company(company)
    deferred_revenue = accounts.search([("code", "=", DEFERRED_REVENUE)], limit=1)
    deferred_expense = accounts.search([("code", "=", DEFERRED_EXPENSE)], limit=1)
    check(
        company.athera_deferred_revenue_account_id == deferred_revenue
        and company.athera_deferred_expense_account_id == deferred_expense
        and company.athera_deferred_journal_id.type == "general",
        f"settings from the l10n_id chart: {deferred_revenue.code} {deferred_revenue.name} /"
        f" {deferred_expense.code} {deferred_expense.name} / {company.athera_deferred_journal_id.name}",
    )
    deferrals = env["athera.deferral"].search([("company_id", "=", company.id)])

    def one(label, state="running"):
        return deferrals.filtered(lambda d: d.source_line_id.name == label and d.state == state)

    contract = one(CONTRACT)
    invoice = contract.source_move_id
    check(
        len(contract) == 1 and invoice.athera_deferral_count == 1 and contract.kind == "revenue",
        f"invoice {invoice.name} ({invoice.invoice_date}, total {invoice.amount_total:,.0f} incl. PPN)"
        f" -> deferral {contract.start_date}..{contract.end_date}, smart button {invoice.athera_deferral_count}",
    )
    check(
        contract.amount == CONTRACT_AMOUNT and len(contract.line_ids) == 12,
        f"deferred amount = line without PPN {contract.amount:,.0f}, schedule 12 x {CONTRACT_AMOUNT / 12:,.0f}",
    )
    initial = contract.initial_move_id
    check(
        initial.state == "posted"
        and initial.date == invoice.date
        and balance(env, company, deferred_revenue, initial) == -CONTRACT_AMOUNT,
        f"deferral entry {initial.name} on the invoice date: Cr {deferred_revenue.code} {CONTRACT_AMOUNT:,}",
    )
    posted = contract.line_ids.filtered("posted")
    check(
        len(posted) == 11 and contract.recognized_amount == 11 * CONTRACT_AMOUNT / 12,
        f"cron: {len(posted)} months recognised = {contract.recognized_amount:,.0f},"
        f" to recognise {contract.remaining_amount:,.0f}",
    )
    income = contract.account_id
    check(
        currency.compare_amounts(
            -balance(env, company, income, invoice | contract.move_ids), contract.recognized_amount
        )
        == 0,
        f"income {income.code} from the contract = recognised {contract.recognized_amount:,.0f}",
    )
    analytic_lines = contract.move_ids.line_ids.filtered(lambda line: line.account_id == income)
    check(
        analytic_lines and all(line.analytic_distribution for line in analytic_lines),
        f"analytic 'Proyek Demo' on all {len(analytic_lines)} income lines of the deferral entries",
    )
    check(contract.move_count == 12, f"deferral smart button: {contract.move_count} journal entries")

    rent = one(RENT)
    check(
        rent.kind == "expense" and len(rent.line_ids) == 24 and len(rent.line_ids.filtered("posted")) == 5,
        f"bill {rent.source_move_id.name}: rent {RENT_AMOUNT:,} over 24 months, 5 recognised",
    )
    check(
        currency.compare_amounts(balance(env, company, deferred_expense, rent.move_ids), rent.remaining_amount) == 0,
        f"{deferred_expense.code} Biaya Dibayar Dimuka from rent = {rent.remaining_amount:,.0f}",
    )
    check(
        currency.compare_amounts(balance(env, company, rent.account_id, rent.source_move_id | rent.move_ids), 5_000_000)
        == 0,
        f"rent expense {rent.account_id.code} = 5 x 1,000,000",
    )

    cancelled, retainer = one(RETAINER, "cancelled"), one(RETAINER)
    reversal = cancelled.initial_move_id.reversal_move_ids
    check(
        len(cancelled) == 1 and reversal.state == "posted" and not cancelled.line_ids,
        f"retainer reset to draft: deferral cancelled, entry {cancelled.initial_move_id.name}"
        f" reversed by {reversal.name}",
    )
    check(
        len(retainer) == 1 and retainer.source_move_id.state == "posted" and not retainer.line_ids.filtered("posted"),
        f"retainer posted again: new deferral {retainer.start_date}..{retainer.end_date}, nothing due yet",
    )
    training = env["account.move.line"].search([("company_id", "=", company.id), ("name", "=", TRAINING)], limit=1)
    check(
        training.parent_state == "posted" and not deferrals.filtered(lambda d: d.source_line_id == training),
        "training inside the invoice month: no deferral",
    )

    running = deferrals.filtered(lambda d: d.state == "running")
    check(
        currency.compare_amounts(
            -balance(env, company, deferred_revenue),
            sum(running.filtered(lambda d: d.kind == "revenue").mapped("remaining_amount")),
        )
        == 0,
        f"GL {deferred_revenue.code} {-balance(env, company, deferred_revenue):,.0f} = deferred revenue to recognise",
    )
    overview = env["athera.accounting.overview"]
    overview.action_open()
    figures = overview.search([("company_id", "=", company.id)]).overview_figures()[0]
    check(
        figures["due_count"] == 0 and currency.compare_amounts(figures["deferred_expense"], rent.remaining_amount) == 0,
        f"overview: revenue to recognise {figures['deferred_revenue']:,.0f},"
        f" expenses {figures['deferred_expense']:,.0f}, due {figures['due_count']}",
    )
    for model, types in (
        ("athera.deferral", ("list", "form", "kanban", "search", "pivot", "graph")),
        ("athera.deferral.line", ("list", "search", "pivot", "graph")),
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
    for name in ("l10n_id", "athera_l10n_id_reports", "athera_account_deferred"):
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
