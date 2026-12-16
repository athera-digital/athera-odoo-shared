# Laundry demo scenario (erp-product Phase 1 step 9.3, docs/SERVICES.md), for `odoo shell`:
#
#   odoo shell -d <db> --no-http < scripts/demo/laundry.py
#
# Needs: point_of_sale, pos_sale, pos_loyalty, purchase_stock, athera_l10n_id_reports,
# athera_l10n_id_pph_final, athera_laundry installed.
# Creates the fictitious non-PKP company "Laundry Demo Athera" (PPh Final 0.5 %) once (existing companies
# are not touched): buy detergent/softener/plastic -> receipt -> bill; a customer buys a prepaid deposit
# (CE eWallet) in POS; four drop-offs as sale orders (kiloan by weight + satuan; reguler, express) ->
# laundry tickets; consumables moved to the usage location; stages through to Siap diambil; pick-up
# paid in POS by loading the sale order (cash, "QRIS (statis)", deposit); one order left unclaimed;
# month-end PPh Final entry. Then checks every step and prints "CHECK ok ..." lines.
# Run it again to re-check only.
import calendar
from datetime import timedelta

from odoo import Command, fields

COMPANY = "Laundry Demo Athera"
SUPPLIER = "UD Pemasok Laundry Contoh (demo)"
CONFIG = "Kasir Laundry Demo"
DEPOSIT = "Deposit Laundry (demo)"
DEPOSIT_TOPUP = 200_000
USAGE = "Pemakaian Laundry (demo)"
UNCLAIMED_DAYS_AGO = 20
# name: (uom xmlid, purchase qty, unit cost, qty used today)
CONSUMABLES = {
    "Deterjen (demo)": ("uom.product_uom_kgm", 5, 25_000, 1.25),
    "Pewangi (demo)": ("uom.product_uom_litre", 5, 20_000, 0.5),
    "Plastik Kemasan (demo)": ("uom.product_uom_unit", 100, 300, 4),
}
# name: (uom xmlid, price, laundry item)
SERVICES = {
    "Cuci Kiloan Reguler (demo)": ("uom.product_uom_kgm", 7_000, True),
    "Cuci Kiloan Express (demo)": ("uom.product_uom_kgm", 12_000, True),
    "Kemeja Satuan (demo)": ("uom.product_uom_unit", 10_000, True),
    "Bed Cover Satuan (demo)": ("uom.product_uom_unit", 35_000, True),
    "Antar Jemput (demo)": ("uom.product_uom_unit", 10_000, False),
}
# customer: (phone, service level xmlid, {service: qty}, bags, how the pick-up is paid)
DROP_OFFS = {
    "Bu Sari (demo)": (
        "0812-0000-0001",
        "athera_laundry.level_regular",
        {"Cuci Kiloan Reguler (demo)": 4.5, "Kemeja Satuan (demo)": 2},
        2,
        "Tunai",
    ),
    "Pak Budi (demo)": (
        "0812-0000-0002",
        "athera_laundry.level_express",
        {"Cuci Kiloan Express (demo)": 3, "Antar Jemput (demo)": 1},
        1,
        "QRIS (statis)",
    ),
    "Mbak Rina (demo)": (
        "0812-0000-0003",
        "athera_laundry.level_regular",
        {"Cuci Kiloan Reguler (demo)": 5},
        1,
        DEPOSIT,
    ),
    "Pak Joko (demo)": (
        "0812-0000-0004",
        "athera_laundry.level_regular",
        {"Cuci Kiloan Reguler (demo)": 2, "Bed Cover Satuan (demo)": 1},
        1,
        None,  # ready for 20 days, not picked up, not paid
    ),
}
DEPOSIT_CUSTOMER = "Mbak Rina (demo)"
UNCLAIMED_CUSTOMER = "Pak Joko (demo)"


def check(ok, message):
    if not ok:
        raise AssertionError(message)
    print(f"CHECK ok {message}")


def find(env, model, name, company):
    return env[model].search([("name", "=", name), ("company_id", "=", company.id)], limit=1)


def order_total(customer):
    return sum(SERVICES[name][1] * qty for name, qty in DROP_OFFS[customer][2].items())


def setup(env, today):
    idr = env.ref("base.IDR")
    idr.active = True
    company = env["res.company"].create(
        {
            "name": COMPANY,
            "country_id": env.ref("base.id").id,
            "currency_id": idr.id,
            "street": "Jl. Contoh Bersih No. 9 (fiktif)",
            "city": "Jakarta",
            "phone": "021000009",
            "vat": "0000000000000009",  # fictitious NPWP (16 digits)
        }
    )
    env.user.company_ids |= company
    env = env(context=dict(env.context, allowed_company_ids=[company.id]))
    env["account.chart.template"].try_loading("id", company=company, install_demo=False)
    company.write({"inventory_valuation": "real_time", "cost_method": "average"})
    warehouse = env["stock.warehouse"].search([("company_id", "=", company.id)], limit=1)
    if not warehouse:  # CE 20 creates none for a company made in odoo shell (logistics.py finding)
        env["stock.warehouse"].create({"name": "Laundry Demo", "code": "LDA", "company_id": company.id})

    accounts = env["account.account"].with_company(company)
    tax_expense = accounts.create({"code": "69990001", "name": "Beban PPh Final (demo)", "account_type": "expense"})
    tax_payable = accounts.create(
        {"code": "21990001", "name": "Utang PPh Final (demo)", "account_type": "liability_current"}
    )
    # Deposit = money owed to the customer until the laundry is done: a liability, not turnover.
    deposit_account = accounts.create(
        {"code": "21990002", "name": "Deposit Pelanggan (demo)", "account_type": "liability_current"}
    )
    misc = env["account.journal"].search([("company_id", "=", company.id), ("type", "=", "general")], limit=1)
    supplies = accounts.create(
        {"code": "51990001", "name": "Beban Bahan Laundry (demo)", "account_type": "expense_direct_cost"}
    )
    # CE 20 books stock leaving to an inventory location only when that location has an account (retail.py)
    usage = env["stock.location"].create(
        {"name": USAGE, "usage": "inventory", "company_id": company.id, "valuation_account_id": supplies.id}
    )
    company.write(
        {
            "athera_pph_final_type": "pt_perorangan",
            "athera_pph_final_start_year": today.year,
            "athera_pph_final_journal_id": misc.id,
            "athera_pph_final_expense_account_id": tax_expense.id,
            "athera_pph_final_payable_account_id": tax_payable.id,
            "athera_laundry_usage_location_id": usage.id,
        }
    )

    Product = env["product.product"]
    category = env["product.category"].create({"name": "Bahan Laundry (demo)"})
    category.with_company(company).write({"property_cost_method": "average", "property_valuation": "real_time"})
    for name, (uom, _qty, _cost, _used) in CONSUMABLES.items():
        Product.create(
            {
                "name": name,
                "type": "consu",
                "is_storable": True,
                "categ_id": category.id,
                "uom_id": env.ref(uom).id,
                "purchase_ok": True,
                "sale_ok": False,
                "taxes_id": [Command.clear()],
                "supplier_taxes_id": [Command.clear()],  # non-PKP supplier: no PPN
                "company_id": company.id,
            }
        )
    for name, (uom, price, item) in SERVICES.items():
        Product.create(
            {
                "name": name,
                "type": "service",
                "uom_id": env.ref(uom).id,
                "list_price": price,
                "athera_laundry_item": item,
                "available_in_pos": True,
                "taxes_id": [Command.clear()],  # non-PKP: no PPN
                "company_id": company.id,
            }
        )
    topup = Product.create(
        {
            "name": DEPOSIT,
            "type": "service",
            "list_price": 0,
            "available_in_pos": True,
            "taxes_id": [Command.clear()],
            "property_account_income_id": deposit_account.id,
            "company_id": company.id,
        }
    )
    program = env["loyalty.program"].create(
        {
            "name": DEPOSIT,
            "program_type": "ewallet",
            "company_id": company.id,
            "trigger_product_ids": [Command.set(topup.ids)],
            "rule_ids": [
                Command.create(
                    {"reward_point_mode": "money", "reward_point_amount": 1, "product_ids": [Command.set(topup.ids)]}
                )
            ],
            "reward_ids": [Command.create({"reward_type": "discount", "discount_mode": "per_point", "discount": 1})],
        }
    )
    spend = program.reward_ids.discount_line_product_id
    spend.write({"taxes_id": [Command.clear()], "property_account_income_id": deposit_account.id})

    env["res.partner"].create({"name": SUPPLIER, "company_id": company.id, "is_company": True, "city": "Jakarta"})
    for customer, (phone, *_rest) in DROP_OFFS.items():
        env["res.partner"].create({"name": customer, "phone": phone, "company_id": company.id, "city": "Jakarta"})

    bank = env["account.journal"].search([("company_id", "=", company.id), ("type", "=", "bank")], limit=1)
    cash = env["account.journal"].search([("company_id", "=", company.id), ("type", "=", "cash")], limit=1)
    cash_pm = env["pos.payment.method"].create(
        {"name": "Tunai", "type": "cash", "journal_id": cash.id, "company_id": company.id}
    )
    # Plain bank method: the customer scans the printed QRIS sticker (DECISIONS 2026-12-16, as release1.py).
    qris_pm = env["pos.payment.method"].create(
        {"name": "QRIS (statis)", "type": "bank", "journal_id": bank.id, "company_id": company.id}
    )
    env["pos.config"].create(
        {
            "name": CONFIG,
            "company_id": company.id,
            "payment_method_ids": [Command.set((cash_pm | qris_pm).ids)],
        }
    )
    return company


def purchase(env, company, today):
    supplier = find(env, "res.partner", SUPPLIER, company)
    order = env["purchase.order"].create(
        {
            "partner_id": supplier.id,
            "company_id": company.id,
            "order_line": [
                Command.create(
                    {
                        "product_id": find(env, "product.product", name, company).id,
                        "product_qty": qty,
                        "price_unit": cost,
                        "tax_ids": [Command.clear()],
                    }
                )
                for name, (_uom, qty, cost, _used) in CONSUMABLES.items()
            ],
        }
    )
    order.button_confirm()
    receipt = order.picking_ids
    for move in receipt.move_ids:
        move.quantity = move.product_uom_qty
        move.picked = True
    receipt.button_validate()
    order.action_create_invoice()
    bill = order.invoice_ids
    bill.write({"invoice_date": today, "ref": "Nota pemasok laundry demo"})
    bill.action_post()


def drop_off(env, company):
    """Counter staff take each drop-off as a sale order; confirming it creates the laundry ticket."""
    for customer, (_phone, level, items, bags, _pay) in DROP_OFFS.items():
        order = env["sale.order"].create(
            {
                "partner_id": find(env, "res.partner", customer, company).id,
                "company_id": company.id,
                "athera_laundry_level_id": env.ref(level).id,
                "order_line": [
                    Command.create(
                        {"product_id": find(env, "product.product", name, company).id, "product_uom_qty": qty}
                    )
                    for name, qty in items.items()
                ],
            }
        )
        order.action_confirm()
        order.athera_laundry_order_ids.bag_count = bags
        if customer == UNCLAIMED_CUSTOMER:  # dropped off weeks ago
            order.athera_laundry_order_ids.date_received = fields.Datetime.now() - timedelta(
                days=UNCLAIMED_DAYS_AGO + 4
            )


def consume(env, company):
    """Detergent, softener and plastic taken from the shelf for today's washes."""
    warehouse = env["stock.warehouse"].search([("company_id", "=", company.id)], limit=1)
    usage = company.athera_laundry_usage_location_id
    picking = env["stock.picking"].create(
        {
            "picking_type_id": warehouse.int_type_id.id,
            "location_id": warehouse.lot_stock_id.id,
            "location_dest_id": usage.id,
            "company_id": company.id,
            "move_ids": [
                Command.create(
                    {
                        "product_id": find(env, "product.product", name, company).id,
                        "product_uom_qty": used,
                        "location_id": warehouse.lot_stock_id.id,
                        "location_dest_id": usage.id,
                        "company_id": company.id,
                    }
                )
                for name, (_uom, _qty, _cost, used) in CONSUMABLES.items()
            ],
        }
    )
    picking.action_confirm()
    for move in picking.move_ids:
        move.quantity = move.product_uom_qty
        move.picked = True
    picking.button_validate()


def process(env, company):
    for laundry in env["athera.laundry.order"].search([("company_id", "=", company.id)]):
        laundry.action_next_stage()  # Diterima -> Dicuci
        laundry.action_next_stage()  # Dicuci -> Disetrika
        if laundry.partner_id.name == UNCLAIMED_CUSTOMER:
            ready = fields.Datetime.now() - timedelta(days=UNCLAIMED_DAYS_AGO)
            laundry.write({"state": "ready", "date_ready": ready})
        else:
            laundry.action_ready()  # opens the wa.me chat in the UI


def pos_line(product, qty, price, **extra):
    return {
        "product_id": product.id,
        "qty": qty,
        "price_unit": price,
        "price_subtotal": qty * price,  # non-PKP: no tax
        "price_subtotal_incl": qty * price,
        "tax_ids": [Command.clear()],
        **extra,
    }


def sell(env, session, uuid, partner, lines, method=None):
    total = sum(values["price_subtotal_incl"] for values in lines)
    payments = []
    if method:
        pm = session.config_id.payment_method_ids.filtered(lambda p: p.name == method)
        payments = [Command.create({"amount": total, "name": fields.Datetime.now(), "payment_method_id": pm.id})]
    env["pos.order"].sync_from_ui(
        [
            {
                "uuid": uuid,
                "name": f"Order {uuid}",
                "session_id": session.id,
                "company_id": session.config_id.company_id.id,
                "pricelist_id": session.config_id.pricelist_id.id,
                "partner_id": partner.id,
                "user_id": env.uid,
                "date_order": fields.Datetime.to_string(fields.Datetime.now()),
                "amount_tax": 0,
                "amount_total": total,
                "amount_paid": total,
                "amount_return": 0,
                "lines": [Command.create(values) for values in lines],
                "payment_ids": payments,
            }
        ]
    )
    return env["pos.order"].search([("uuid", "=", uuid)])


def pos(env, company):
    """Deposit top-up, then each pick-up: the cashier loads the sale order in POS and takes payment."""
    config = find(env, "pos.config", CONFIG, company)
    config.open_ui()
    session = config.current_session_id
    session.set_opening_control(0, "Demo")
    stamp = fields.Date.today().isoformat()
    program = find(env, "loyalty.program", DEPOSIT, company)
    rina = find(env, "res.partner", DEPOSIT_CUSTOMER, company)
    topup = find(env, "product.product", DEPOSIT, company)
    topup_line = pos_line(topup, 1, DEPOSIT_TOPUP, gift_card_vals={"program_id": program.id})  # as the POS UI
    sell(env, session, f"laundry-demo-{stamp}-0", rina, [topup_line], "Tunai")

    for n, (customer, (_phone, _level, _items, _bags, pay)) in enumerate(DROP_OFFS.items(), 1):
        if not pay:
            continue
        partner = find(env, "res.partner", customer, company)
        sale = env["sale.order"].search([("partner_id", "=", partner.id)], limit=1)
        lines = [
            pos_line(
                sol.product_id,
                sol.product_uom_qty,
                sol.price_unit,
                sale_order_origin_id=sale.id,
                sale_order_line_id=sol.id,
            )
            for sol in sale.order_line
        ]
        method = pay
        if pay == DEPOSIT:
            card = env["loyalty.card"].search([("program_id", "=", program.id), ("partner_id", "=", partner.id)])
            reward = program.reward_ids[:1]
            total = sum(values["price_subtotal_incl"] for values in lines)
            lines.append(
                pos_line(
                    reward.discount_line_product_id,
                    1,
                    -total,
                    is_reward_line=True,
                    reward_id=reward.id,
                    card_id=card.id,
                )
            )
            method = None  # fully paid from the deposit
        sell(env, session, f"laundry-demo-{stamp}-{n}", partner, lines, method)
        sale.athera_laundry_order_ids.action_done()

    payments = session.order_ids.payment_ids
    counted = {
        pm.id: sum(payments.filtered(lambda p, m=pm: p.payment_method_id == m).mapped("amount"))
        for pm in config.payment_method_ids
    }  # cashier counts exactly what was taken
    result = session.close_session_from_ui(counted)
    if result.get("status") is False:
        raise AssertionError(f"POS close refused: {result}")


def month_end(env, company, today):
    move_id = env["athera.pph.final"].create_draft_entry(today.year, today.month, company.id)
    env["account.move"].browse(move_id).action_post()


def verify(env, company):
    currency = company.currency_id

    def same(a, b):
        return currency.compare_amounts(a, b) == 0

    purchase_total = sum(qty * cost for _uom, qty, cost, _used in CONSUMABLES.values())
    order = env["purchase.order"].search([("company_id", "=", company.id)], limit=1)
    receipt, bill = order.picking_ids[:1], order.invoice_ids[:1]
    check(order.state == "purchase" and receipt.state == "done", f"purchase {order.name}, receipt {receipt.name} done")
    check(
        bill.state == "posted" and same(bill.amount_total, purchase_total) and not bill.amount_tax,
        f"vendor bill {bill.name} posted {bill.amount_total:,.0f} (no PPN)",
    )

    Laundry = env["athera.laundry.order"]
    tickets = {}
    for customer, (_phone, level, items, bags, _pay) in DROP_OFFS.items():
        sale = env["sale.order"].search([("partner_id.name", "=", customer), ("company_id", "=", company.id)])
        laundry = sale.athera_laundry_order_ids
        tickets[customer] = laundry
        kg = sum(qty for name, qty in items.items() if SERVICES[name][0] == "uom.product_uom_kgm")
        pieces = sum(
            qty for name, qty in items.items() if SERVICES[name][2] and SERVICES[name][0] != "uom.product_uom_kgm"
        )
        check(
            sale.state == "sale"
            and len(laundry) == 1
            and laundry.name.startswith("LDR/")
            and same(sale.amount_total, order_total(customer))
            and not sale.amount_tax,
            f"drop-off {sale.name} {customer}: ticket {laundry.name}, {sale.amount_total:,.0f} (no PPN)",
        )
        promised = laundry.service_level_id.promised_date(laundry.date_received, company)
        local = fields.Datetime.context_timestamp(laundry, laundry.date_promised)
        check(
            laundry.service_level_id == env.ref(level)
            and laundry.date_promised == promised
            and laundry.weight_kg == kg
            and laundry.item_count == pieces
            and laundry.bag_count == bags,
            f"  {laundry.service_level_id.name}: {laundry.weight_kg:g} kg + {laundry.item_count} potong, "
            f"{bags} kantong, janji selesai {local:%d-%m %H:%M}",
        )
    express = tickets["Pak Budi (demo)"]
    regular = tickets["Bu Sari (demo)"]
    check(
        express.date_promised - express.date_received < regular.date_promised - regular.date_received,
        f"express {express.name} promised before reguler {regular.name}",
    )

    labels = env["ir.actions.report"]._render_qweb_html("athera_laundry.report_label", regular.ids)[0].decode()
    check(
        regular.name in labels and "Kantong 2/2" in labels,
        f"label {regular.name}: one per bag ({regular.bag_count})",
    )
    url = regular.whatsapp_url()
    check(
        url.startswith("https://wa.me/6281200000001?text=") and regular.name.replace("/", "%2F") in url,
        f"wa.me {url[:40]}…",
    )

    config = find(env, "pos.config", CONFIG, company)
    session = env["pos.session"].search([("config_id", "=", config.id)], order="id desc", limit=1)
    posted = session.move_ids and all(move.state == "posted" for move in session.move_ids)
    check(session.state == "closed" and session.name != "/" and posted, f"POS session {session.name} closed")
    program = find(env, "loyalty.program", DEPOSIT, company)
    card = env["loyalty.card"].search([("program_id", "=", program.id), ("partner_id.name", "=", DEPOSIT_CUSTOMER)])
    spent = order_total(DEPOSIT_CUSTOMER)
    check(
        same(card.points, DEPOSIT_TOPUP - spent),
        f"deposit {DEPOSIT_CUSTOMER}: top-up {DEPOSIT_TOPUP:,} - used {spent:,} = balance {card.points:,.0f}",
    )
    for customer, (_phone, _level, _items, _bags, pay) in DROP_OFFS.items():
        laundry = tickets[customer]
        sale = laundry.sale_order_id
        if not pay:
            continue
        pos_order = sale.order_line.pos_order_line_ids.order_id
        methods = pos_order.payment_ids.payment_method_id.mapped("name") or [DEPOSIT]
        check(
            laundry.state == "done" and same(sale.amount_unpaid, 0) and methods == [pay],
            f"pick-up {laundry.name} paid in POS {pos_order.name} by {pay}: Diambil, sisa tagihan 0",
        )
    unclaimed = tickets[UNCLAIMED_CUSTOMER]
    rows = Laundry.with_company(company).unclaimed(company.id)
    check(
        [row["ticket"] for row in rows] == [unclaimed.name]
        and rows[0]["days_waiting"] >= UNCLAIMED_DAYS_AGO
        and same(rows[0]["amount_due"], order_total(UNCLAIMED_CUSTOMER)),
        f"belum diambil: {unclaimed.name} {rows[0]['days_waiting']} hari, sisa tagihan {rows[0]['amount_due']:,.0f}",
    )

    day = fields.Date.context_today(regular, regular.date_received)
    used_cost = sum(cost * used for _uom, _qty, cost, used in CONSUMABLES.values())
    kg_today = sum(t.weight_kg for c, t in tickets.items() if c != UNCLAIMED_CUSTOMER)
    cost = env["athera.laundry.report"].consumable_cost(day, day, company.id)
    check(
        same(cost["total_cost"], used_cost)
        and cost["kg"] == kg_today
        and same(cost["cost_per_kg"], used_cost / kg_today),
        f"biaya bahan {day}: {cost['total_cost']:,.0f} / {cost['kg']:g} kg = {cost['cost_per_kg']:,.2f} per kg",
    )
    wizard = env["athera.laundry.cost.wizard"].create({"date_from": day, "date_to": day, "company_id": company.id})
    wizard.action_xlsx()
    check(bytes(wizard.file_data).startswith(b"PK"), f"biaya bahan XLSX {wizard.file_name}")
    stock_value = 0.0
    for name, (_uom, qty, unit_cost, used) in CONSUMABLES.items():
        product = find(env, "product.product", name, company).with_company(company)
        check(
            abs(product.qty_available - (qty - used)) < 1e-6 and same(product.total_value, (qty - used) * unit_cost),
            f"  {name}: left {product.qty_available:g} {product.uom_id.name}, valued {product.total_value:,.0f}",
        )
        stock_value += product.total_value
    check(same(stock_value, purchase_total - used_cost), f"stock valuation {stock_value:,.0f}")
    category = find(env, "product.product", next(iter(CONSUMABLES)), company).categ_id.with_company(company)
    stock_account = category.property_stock_valuation_account_id or company.account_stock_valuation_id
    gl_stock = sum(
        env["account.move.line"]
        .search([("account_id", "=", stock_account.id), ("parent_state", "=", "posted")])
        .mapped("balance")
    )
    check(same(stock_value, gl_stock), f"  = GL {stock_account.code} {gl_stock:,.0f}")

    deposit_account = card.program_id.reward_ids.discount_line_product_id.with_company(
        company
    ).property_account_income_id
    deposit = -sum(
        env["account.move.line"]
        .search([("account_id", "=", deposit_account.id), ("parent_state", "=", "posted")])
        .mapped("balance")
    )
    check(same(deposit, card.points), f"{deposit_account.display_name} balance {deposit:,.0f} = deposit left")

    revenue_expected = sum(order_total(c) for c, v in DROP_OFFS.items() if v[4])
    pph = env["athera.pph.final"].monthly(day.year, company.id)["months"][day.month - 1]
    tax = currency.round(revenue_expected * 0.005)
    check(
        same(pph["turnover"], revenue_expected) and same(pph["tax"], tax),
        f"PPh Final {pph['label']}: omzet {pph['turnover']:,.0f} (deposit not counted), tax {pph['tax']:,.2f}",
    )
    ref = f"PPh Final UMKM {day.year}-{day.month:02d}"
    entry = env["account.move"].search([("company_id", "=", company.id), ("ref", "=", ref)])
    check(entry.state == "posted" and same(entry.amount_total, tax), f"{ref} entry {entry.name} posted {tax:,.2f}")

    report = env["athera.l10n.id.report"]
    month_end = day.replace(day=calendar.monthrange(day.year, day.month)[1])
    pl = report.profit_loss(str(day.replace(day=1)), str(month_end), company.id)
    bs = report.balance_sheet(str(month_end), company.id)
    revenue, net = pl["totals"]["revenue"][0], pl["totals"]["net_profit"][0]
    assets, liab_equity = bs["totals"]["total_assets"][0], bs["totals"]["total_liabilities_equity"][0]
    check(
        same(revenue, revenue_expected) and same(net, revenue_expected - used_cost - tax),
        f"laba rugi {day:%Y-%m}: revenue {revenue:,.0f} - bahan {used_cost:,.0f} - PPh Final {tax:,.2f}"
        f" = net {net:,.2f}",
    )
    check(same(assets, liab_equity), f"neraca balanced {assets:,.2f}")


def main(env):
    admin = env.ref("base.user_admin")
    env = env(user=admin)
    for name in (
        "point_of_sale",
        "pos_sale",
        "pos_loyalty",
        "purchase_stock",
        "athera_l10n_id_reports",
        "athera_l10n_id_pph_final",
        "athera_laundry",
    ):
        module = env["ir.module.module"].sudo().search([("name", "=", name)])
        check(module.state == "installed", f"module {name} installed")
    today = fields.Date.context_today(env["res.users"])
    company = env["res.company"].search([("name", "=", COMPANY)], limit=1)
    created = not company
    if created:
        company = setup(env(su=True), today)
    env = env(context=dict(env.context, allowed_company_ids=[company.id]))
    if created:
        sudo = env(su=True)
        purchase(sudo, company, today)
        drop_off(sudo, company)
        consume(sudo, company)
        process(sudo, company)
        pos(sudo, company)
        month_end(sudo, company, today)
    verify(env, company)
    env.cr.commit()
    print(f"DEMO ok company {company.name} (id {company.id}){' created' if created else ''}")


main(env)  # noqa: F821 - `env` is provided by odoo shell
