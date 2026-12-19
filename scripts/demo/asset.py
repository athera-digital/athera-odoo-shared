# Fixed-assets demo scenario (erp-product Phase 5 step A5.3, docs/PHASE5.md), for `odoo shell`:
#
#   odoo shell -d <db> --no-http < scripts/demo/asset.py
#
# Needs: l10n_id, athera_l10n_id_reports, athera_asset installed.
# Creates the fictitious PKP company "Kantor Demo Athera" once (existing companies are not touched), with categories
# on the l10n_id fixed-asset accounts:
# - a vendor bill 11 months ago (laptop + printer, PPN masukan) -> two running assets (category creates confirmed
#   assets from bills); monthly depreciation posted by the cron up to last month;
# - a car taken over from earlier books (opening entry: cost, 18 months of accumulated depreciation) with a 5-year
#   commercial life against fiscal group 2 (8 years) -> fiscal correction; a body upgrade capitalised this month;
# - a bill this month for a meeting table -> draft asset (category creates drafts) -> confirm, back to draft, confirm;
# - the printer sold today -> disposal entry + customer invoice, gain on the gain/loss account.
# Then checks every step and prints "CHECK ok ..." lines. Run it again to re-check only.
from datetime import date, timedelta

from odoo import Command, fields

from odoo.addons.athera_asset.models.depreciation import fiscal_year, month_end, month_index, month_start

COMPANY = "Kantor Demo Athera"
VENDOR_IT = "PT Toko Komputer Contoh (demo)"
VENDOR_FURNITURE = "CV Mebel Contoh (demo)"
BUYER = "CV Pembeli Bekas Contoh (demo)"
LAPTOP, PRINTER, CAR, TABLE = (
    "Laptop Kantor (demo)",
    "Printer Laser (demo)",
    "Mobil Operasional (demo)",
    "Meja Rapat (demo)",
)
LAPTOP_COST, PRINTER_COST, TABLE_COST = 30_000_000, 6_000_000, 8_000_000
CAR_COST, CAR_MONTHS, CAR_OPENING_MONTHS = 240_000_000, 60, 18  # 5-year commercial life; 18 months in earlier books
CAR_UPGRADE = 12_000_000
PRINTER_PRICE = 5_000_000
# category: (fiscal group, months, asset, accumulated, expense account codes in the l10n_id chart, create from bill)
CATEGORIES = {
    "Perlengkapan IT": ("g1", 48, "12210400", "12281400", "67100060", "running"),
    "Kendaraan Operasional": ("g2", CAR_MONTHS, "12210310", "12281310", "67100040", "no"),
    "Perabot (Kayu/Rotan)": ("g1", 48, "12210500", "12281500", "67100100", "draft"),
}
GAIN_ACCOUNT = "81100050"  # Keuntungan Penjualan Aset Tetap: disposal book value (debit) and sale price (credit)


def check(ok, message):
    if not ok:
        raise AssertionError(message)
    print(f"CHECK ok {message}")


def find(env, model, name, company):
    return env[model].search([("name", "=", name), ("company_id", "=", company.id)], limit=1)


def account(env, company, code):
    return env["account.account"].with_company(company).search([("code", "=", code)], limit=1)


def balance(env, company, accounts):
    lines = env["account.move.line"].search(
        [("company_id", "=", company.id), ("account_id", "in", accounts.ids), ("parent_state", "=", "posted")]
    )
    return sum(lines.mapped("balance"))


def setup(env):
    idr = env.ref("base.IDR")
    idr.active = True
    company = env["res.company"].create(
        {
            "name": COMPANY,
            "country_id": env.ref("base.id").id,
            "currency_id": idr.id,
            "street": "Jl. Contoh Perkantoran No. 5 (fiktif)",
            "city": "Jakarta",
            "phone": "021000005",
            "vat": "0000000000000005",  # fictitious NPWP (16 digits)
        }
    )
    env.user.company_ids |= company
    env = env(context=dict(env.context, allowed_company_ids=[company.id]))
    env["account.chart.template"].try_loading("id", company=company, install_demo=False)

    misc = env["account.journal"].search([("company_id", "=", company.id), ("type", "=", "general")], limit=1)
    gain = account(env, company, GAIN_ACCOUNT)
    for name, (group, months, asset, accum, expense, from_bill) in CATEGORIES.items():
        env["athera.asset.category"].create(
            {
                "name": name,
                "company_id": company.id,
                "fiscal_group": group,
                "method": "linear",
                "months": months,
                "account_asset_id": account(env, company, asset).id,
                "account_depreciation_id": account(env, company, accum).id,
                "account_expense_id": account(env, company, expense).id,
                "account_disposal_id": gain.id,
                "journal_id": misc.id,
                "create_from_bill": from_bill,
            }
        )
    for name in (VENDOR_IT, VENDOR_FURNITURE, BUYER):
        env["res.partner"].create(
            {"name": name, "company_id": company.id, "is_company": True, "country_id": env.ref("base.id").id}
        )
    env["account.account"].with_company(company).create(
        {"code": "21990005", "name": "Utang Karoseri (demo)", "account_type": "liability_current"}
    )
    return company


def bill(env, company, vendor, day, lines):
    """Posted vendor bill with PPN masukan; ``lines`` = [(label, account code, amount)]."""
    tax = company.account_purchase_tax_id
    move = env["account.move"].create(
        {
            "move_type": "in_invoice",
            "partner_id": find(env, "res.partner", vendor, company).id,
            "invoice_date": day,
            "ref": f"Demo aset {vendor}",
            "invoice_line_ids": [
                Command.create(
                    {
                        "name": label,
                        "account_id": account(env, company, code).id,
                        "quantity": 1,
                        "price_unit": amount,
                        "tax_ids": [Command.set(tax.ids)],
                    }
                )
                for label, code, amount in lines
            ],
        }
    )
    move.action_post()
    return move


def scenario(env, company, today):
    now = month_index(today)
    assets = env["athera.asset"]
    it_code = CATEGORIES["Perlengkapan IT"][2]
    bill(env, company, VENDOR_IT, month_start(now - 11) + timedelta(days=14), [
        (LAPTOP, it_code, LAPTOP_COST),
        (PRINTER, it_code, PRINTER_COST),
    ])  # fmt: skip

    # Car from earlier books: opening entry on the day before the first month of this demo's board.
    car_category = find(env, "athera.asset.category", "Kendaraan Operasional", company)
    opening_date = month_end(now - 12)
    opening = CAR_COST * CAR_OPENING_MONTHS / CAR_MONTHS
    fiscal_opening = CAR_COST * CAR_OPENING_MONTHS / 96  # group 2: 8 years
    equity = env["account.account"].with_company(company).search([("account_type", "=", "equity")], limit=1)
    entry = env["account.move"].create(
        {
            "move_type": "entry",
            "date": opening_date,
            "ref": f"Saldo awal {CAR}",
            "journal_id": car_category.journal_id.id,
            "line_ids": [
                Command.create({"account_id": car_category.account_asset_id.id, "debit": CAR_COST}),
                Command.create({"account_id": car_category.account_depreciation_id.id, "credit": opening}),
                Command.create({"account_id": equity.id, "credit": CAR_COST - opening}),
            ],
        }
    )
    entry.action_post()
    car = assets.create(
        {
            "name": CAR,
            "category_id": car_category.id,
            "acquisition_date": month_start(now - 12 - CAR_OPENING_MONTHS + 1),
            "original_value": CAR_COST,
            "opening_date": opening_date,
            "opening_depreciation": opening,
            "fiscal_opening_depreciation": fiscal_opening,
        }
    )
    car.action_confirm()

    env["athera.asset"]._cron_post_due()  # every month up to last month

    upgrade = env["athera.asset.modify"].create(
        {
            "asset_id": car.id,
            "date": today.replace(day=1),
            "change_type": "capitalize",
            "amount": CAR_UPGRADE,
            "account_id": account(env, company, "21990005").id,
            "reason": "Karoseri boks (demo)",
        }
    )
    upgrade.action_apply()

    furniture_code = CATEGORIES["Perabot (Kayu/Rotan)"][2]
    bill(env, company, VENDOR_FURNITURE, today.replace(day=1), [(TABLE, furniture_code, TABLE_COST)])
    table = find(env, "athera.asset", TABLE, company)
    check(table.state == "draft", f"asset {table.display_name} created as draft from the furniture bill")
    table.action_confirm()
    table.action_set_draft()
    table.action_confirm()

    printer = find(env, "athera.asset", PRINTER, company)
    sale = env["athera.asset.dispose"].create(
        {
            "asset_id": printer.id,
            "date": today,
            "mode": "sale",
            "partner_id": find(env, "res.partner", BUYER, company).id,
            "price": PRINTER_PRICE,
        }
    )
    sale.action_dispose()
    printer.sale_invoice_id.action_post()


def verify(env, company, today):
    now = month_index(today)
    currency = company.currency_id
    assets = env["athera.asset"].search([("company_id", "=", company.id)])
    laptop, printer, car, table = (assets.filtered(lambda a, n=n: a.name == n) for n in (LAPTOP, PRINTER, CAR, TABLE))
    check(len(assets) == 4 and all((laptop, printer, car, table)), f"4 assets: {', '.join(assets.mapped('code'))}")

    it_bill = laptop.bill_move_id
    check(
        it_bill.state == "posted" and it_bill.athera_bill_asset_count == 2 and it_bill == printer.bill_move_id,
        f"bill {it_bill.name} ({it_bill.invoice_date}) -> 2 assets (smart button {it_bill.athera_bill_asset_count})",
    )
    check(
        laptop.original_value == LAPTOP_COST and printer.original_value == PRINTER_COST,
        f"asset cost = bill line without PPN: {LAPTOP_COST:,} / {PRINTER_COST:,}",
    )

    posted = laptop.line_ids.filtered("move_id")
    per_month = LAPTOP_COST / 48
    check(
        laptop.state == "running" and len(posted) == 11 and laptop.depreciated_amount == 11 * per_month,
        f"{laptop.code}: 11 months posted x {per_month:,.0f} = {laptop.depreciated_amount:,.0f}",
    )
    total = sum(laptop.line_ids.mapped("amount"))
    check(
        currency.compare_amounts(total, laptop.value - laptop.salvage_value) == 0,
        f"{laptop.code}: board sum {total:,.0f} = cost - salvage",
    )
    check(laptop.move_count == len(posted), f"{laptop.code}: smart button {laptop.move_count} journal entries")
    due = env["athera.asset.line"].search(
        [("company_id", "=", company.id), ("posted", "=", False), ("date", "<", month_start(now))]
    )
    check(not due, "cron: no depreciation line before this month left unposted")

    car_months = CAR_MONTHS - CAR_OPENING_MONTHS
    first = car.line_ids.sorted("date")[:1]
    check(
        first.date == month_end(now - 11)
        and first.amount == CAR_COST * (1 - CAR_OPENING_MONTHS / CAR_MONTHS) / car_months,
        f"{car.code}: board starts after the opening ({car.opening_depreciation:,.0f}) at {first.amount:,.0f}/month",
    )
    change = car.change_ids
    check(
        change.change_type == "capitalize" and change.move_id.state == "posted" and car.value == CAR_COST + CAR_UPGRADE,
        f"{car.code}: capitalised {CAR_UPGRADE:,} -> gross value {car.value:,.0f} (entry {change.move_id.name})",
    )
    left = sum(car.line_ids.filtered(lambda line: not line.move_id).mapped("amount"))
    check(
        currency.compare_amounts(left, car.book_value - car.salvage_value) == 0,
        f"{car.code}: unposted board {left:,.0f} = book value {car.book_value:,.0f}",
    )
    year = fiscal_year(now, int(company.fiscalyear_last_month))
    row = car.fiscal_line_ids.filtered(lambda line: line.fiscal_year == year)
    check(
        row.correction > 0 and currency.compare_amounts(row.correction, row.commercial_amount - row.amount) == 0,
        f"{car.code} {year}: commercial {row.commercial_amount:,.0f} - fiscal (group 2) {row.amount:,.0f}"
        f" = fiscal correction {row.correction:,.0f}",
    )

    check(
        table.state == "running" and table.bill_move_id and len(table.line_ids) == 48,
        f"{table.code}: draft -> confirmed -> draft -> confirmed, board 48 months",
    )

    gain = account(env, company, GAIN_ACCOUNT)
    invoice = printer.sale_invoice_id
    book = PRINTER_COST - 11 * PRINTER_COST / 48
    check(
        printer.state == "disposed" and printer.disposal_move_id.state == "posted" and invoice.state == "posted",
        f"{printer.code} sold {printer.disposal_date}: book value {book:,.0f}, entry {printer.disposal_move_id.name},"
        f" invoice {invoice.name} {invoice.amount_total:,.0f}",
    )
    result = -balance(env, company, gain)
    check(currency.compare_amounts(result, PRINTER_PRICE - book) == 0, f"gain on sale {result:,.0f} on {gain.code}")
    disposal_row = printer.fiscal_line_ids.filtered(lambda line: line.fiscal_disposal_value)
    check(len(disposal_row) == 1, f"{printer.code}: fiscal schedule {disposal_row.fiscal_year} shows the disposal")

    for name in CATEGORIES:
        category = find(env, "athera.asset.category", name, company)
        kept = assets.filtered(lambda a, c=category: a.category_id == c and a.state != "disposed")
        cost = balance(env, company, category.account_asset_id)
        accumulated = -balance(env, company, category.account_depreciation_id)
        check(
            currency.compare_amounts(cost, sum(kept.mapped("value"))) == 0
            and currency.compare_amounts(accumulated, sum(kept.mapped("depreciated_amount"))) == 0,
            f"{name}: GL {category.account_asset_id.code} {cost:,.0f} / {category.account_depreciation_id.code}"
            f" {accumulated:,.0f} = register",
        )
    expense_accounts = env["athera.asset.category"].search([("company_id", "=", company.id)]).account_expense_id
    expense = balance(env, company, expense_accounts)
    board = sum(
        env["athera.asset.line"].search([("company_id", "=", company.id), ("posted", "=", True)]).mapped("amount")
    )
    check(currency.compare_amounts(expense, board) == 0, f"depreciation expense in GL {expense:,.0f} = posted board")

    overview = env["athera.asset.overview"]
    overview.action_open()
    figures = overview.search([("company_id", "=", company.id)]).overview_figures()[0]
    running = assets.filtered(lambda a: a.state == "running")
    check(
        figures["running_count"] == len(running)
        and currency.compare_amounts(figures["book_value"], sum(running.mapped("book_value"))) == 0
        and figures["due_count"] == 0,
        f"overview: {figures['running_count']} running, book value {figures['book_value']:,.0f},"
        f" depreciation this year {figures['depreciation_year']:,.0f}",
    )
    for model, types in (
        ("athera.asset", ("list", "form", "kanban", "search", "pivot", "graph")),
        ("athera.asset.line", ("list", "search", "pivot", "graph")),
        ("athera.asset.fiscal.line", ("list", "search", "pivot", "graph")),
    ):
        views = env["ir.ui.view"].search([("model", "=", model), ("type", "in", types), ("mode", "=", "primary")])
        missing = set(types) - set(views.mapped("type"))
        env[model].get_views([(False, view_type) for view_type in types])
        check(not missing, f"{model}: views {', '.join(types)} load")

    report = env["athera.l10n.id.report"]
    bs = report.balance_sheet(str(today), company.id)
    total_assets, liab_equity = bs["totals"]["total_assets"][0], bs["totals"]["total_liabilities_equity"][0]
    check(currency.compare_amounts(total_assets, liab_equity) == 0, f"neraca balanced {total_assets:,.0f}")
    start = date(today.year, 1, 1)
    pl = report.profit_loss(str(start), str(today), company.id)
    check(pl["totals"]["net_profit"][0] < 0, f"laba rugi {start}..{today}: net {pl['totals']['net_profit'][0]:,.0f}")


def main(env):
    admin = env.ref("base.user_admin")
    env = env(user=admin)
    for name in ("l10n_id", "athera_l10n_id_reports", "athera_asset"):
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
