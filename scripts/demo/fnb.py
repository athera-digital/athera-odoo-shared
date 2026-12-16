# FnB demo scenario (erp-product Phase 1 step 6.3, docs/FNB.md), for `odoo shell`:
#
#   odoo shell -d <db> --no-http < scripts/demo/fnb.py
#
# Needs: pos_restaurant, pos_self_order, pos_mrp, purchase_stock, athera_l10n_id_reports, athera_fnb installed.
# Creates the fictitious company "Kedai Demo Athera" once (existing companies are not touched):
# purchase ingredients -> receipt -> vendor bill; menu items with kit BoMs (recipes); a POS restaurant
# order at a table with 5 % service charge (CE `pos.preset` service fee) + PBJT 10 %, paid by
# "QRIS (statis)"; session close. Then checks every step and prints "CHECK ok ..." lines.
# Run it again to re-check only.
from datetime import date

from odoo import Command, fields

COMPANY = "Kedai Demo Athera"
SUPPLIER = "UD Pemasok Bahan Contoh (demo)"
CONFIG = "Kasir Kedai Demo"
PRESET = "Makan di tempat (demo)"
SERVICE = "Service Charge 5% (demo)"
SERVICE_RATE = 0.05
# name: (uom xmlid, purchase qty, unit cost)
INGREDIENTS = {
    "Beras (demo)": ("uom.product_uom_kgm", 10, 14_000),
    "Telur (demo)": ("uom.product_uom_unit", 30, 2_500),
    "Daging Ayam (demo)": ("uom.product_uom_kgm", 5, 45_000),
    "Teh Kering (demo)": ("uom.product_uom_kgm", 1, 80_000),
    "Gula Pasir (demo)": ("uom.product_uom_kgm", 2, 16_000),
}
# menu item: (price, {ingredient: qty per portion})
MENU = {
    "Nasi Goreng Ayam (demo)": (35_000, {"Beras (demo)": 0.2, "Telur (demo)": 1, "Daging Ayam (demo)": 0.1}),
    "Es Teh Manis (demo)": (8_000, {"Teh Kering (demo)": 0.01, "Gula Pasir (demo)": 0.02}),
}
ORDER = {"Nasi Goreng Ayam (demo)": 2, "Es Teh Manis (demo)": 2}


def check(ok, message):
    if not ok:
        raise AssertionError(message)
    print(f"CHECK ok {message}")


def recipe_cost(item):
    return sum(qty * INGREDIENTS[name][2] for name, qty in MENU[item][1].items())


def setup(env):
    idr = env.ref("base.IDR")
    idr.active = True
    company = env["res.company"].create(
        {
            "name": COMPANY,
            "country_id": env.ref("base.id").id,
            "currency_id": idr.id,
            "street": "Jl. Contoh Kuliner No. 3 (fiktif)",
            "city": "Jakarta",
            "phone": "021000001",
            "vat": "0000000000000003",  # fictitious NPWP (16 digits)
        }
    )
    env.user.company_ids |= company
    env = env(context=dict(env.context, allowed_company_ids=[company.id]))
    env["account.chart.template"].try_loading("id", company=company, install_demo=False)
    company.write({"inventory_valuation": "real_time", "cost_method": "average", "athera_pbjt_rate": 10})
    company.action_athera_create_pbjt_tax()
    pbjt = company.athera_pbjt_tax_id

    Product = env["product.product"]
    category = env["product.category"].create({"name": "Bahan Baku (demo)"})
    category.with_company(company).write({"property_cost_method": "average", "property_valuation": "real_time"})
    ingredients = {
        name: Product.create(
            {
                "name": name,
                "type": "consu",
                "is_storable": True,
                "categ_id": category.id,
                "uom_id": env.ref(uom).id,
                "purchase_ok": True,
                "sale_ok": False,
                "taxes_id": [Command.clear()],
                "supplier_taxes_id": [Command.clear()],  # fresh food: no PPN on the bill
                "company_id": company.id,
            }
        )
        for name, (uom, _qty, _cost) in INGREDIENTS.items()
    }
    for name, (price, recipe) in MENU.items():
        item = Product.create(
            {
                "name": name,
                "type": "consu",
                "list_price": price,
                "available_in_pos": True,
                "taxes_id": [Command.set(pbjt.ids)],
                "company_id": company.id,
            }
        )
        env["mrp.bom"].create(
            {
                "product_tmpl_id": item.product_tmpl_id.id,
                "type": "phantom",
                "product_qty": 1,
                "company_id": company.id,
                "bom_line_ids": [
                    Command.create({"product_id": ingredients[i].id, "product_qty": qty}) for i, qty in recipe.items()
                ],
            }
        )
    service = Product.create(
        {
            "name": SERVICE,
            "type": "service",
            "list_price": 0,
            "available_in_pos": True,
            "taxes_id": [Command.set(pbjt.ids)],  # service charge is in the PBJT base (Pergub DKI 35/2024 Pasal 8)
            "company_id": company.id,
        }
    )
    env["res.partner"].create({"name": SUPPLIER, "company_id": company.id, "is_company": True, "city": "Jakarta"})

    preset = env["pos.preset"].create(
        {
            "name": PRESET,
            "service_fee": True,
            "service_fee_product_id": service.id,
            "service_fee_type": "percent",
            "service_fee_amount": SERVICE_RATE,
            "service_fee_based_on": "post_discount",
        }
    )
    bank = env["account.journal"].search([("company_id", "=", company.id), ("type", "=", "bank")], limit=1)
    cash = env["account.journal"].search([("company_id", "=", company.id), ("type", "=", "cash")], limit=1)
    cash_pm = env["pos.payment.method"].create(
        {"name": "Tunai", "type": "cash", "journal_id": cash.id, "company_id": company.id}
    )
    # Plain bank method: the customer scans the printed QRIS sticker (DECISIONS 2026-12-16, as release1.py).
    qris_pm = env["pos.payment.method"].create(
        {"name": "QRIS (statis)", "type": "bank", "journal_id": bank.id, "company_id": company.id}
    )
    floor = env["restaurant.floor"].create({"name": "Lantai 1"})  # before the config: else CE adds a default floor
    env["restaurant.table"].create([{"floor_id": floor.id, "table_number": n, "seats": 4} for n in (1, 2, 3, 4)])
    env["pos.config"].create(
        {
            "name": CONFIG,
            "floor_ids": [Command.set(floor.ids)],
            "company_id": company.id,
            "module_pos_restaurant": True,
            "use_presets": True,
            "default_preset_id": preset.id,
            "available_preset_ids": [Command.set(preset.ids)],
            "payment_method_ids": [Command.set((cash_pm | qris_pm).ids)],
            "self_ordering_mode": "mobile",  # QR menu + ordering at the table, pay at the counter
            "self_ordering_service_mode": "table",
            "self_ordering_pay_after": "meal",
        }
    )
    return company


def purchase(env, company, today):
    supplier = env["res.partner"].search([("name", "=", SUPPLIER), ("company_id", "=", company.id)], limit=1)
    Product = env["product.product"]
    order = env["purchase.order"].create(
        {
            "partner_id": supplier.id,
            "company_id": company.id,
            "order_line": [
                Command.create(
                    {
                        "product_id": Product.search([("name", "=", name), ("company_id", "=", company.id)]).id,
                        "product_qty": qty,
                        "price_unit": cost,
                        "tax_ids": [Command.clear()],
                    }
                )
                for name, (_uom, qty, cost) in INGREDIENTS.items()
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
    bill.write({"invoice_date": today, "ref": "Nota pemasok demo"})
    bill.action_post()


def pos_order(env, company):
    config = env["pos.config"].search([("name", "=", CONFIG), ("company_id", "=", company.id)], limit=1)
    config.open_ui()
    session = config.current_session_id
    session.set_opening_control(0, "Demo")
    Product = env["product.product"]
    preset = config.default_preset_id
    table = env["restaurant.table"].search([("floor_id.pos_config_ids", "in", config.ids), ("table_number", "=", 1)])
    currency = company.currency_id

    def line(product, qty, price):
        taxes = product.taxes_id.compute_all(price, currency, qty, product=product)
        return {
            "product_id": product.id,
            "qty": qty,
            "price_unit": price,
            "price_subtotal": taxes["total_excluded"],
            "price_subtotal_incl": taxes["total_included"],
            "tax_ids": [Command.set(product.taxes_id.ids)],
        }

    lines = []
    for name, qty in ORDER.items():
        product = Product.search([("name", "=", name), ("company_id", "=", company.id)])
        lines.append(line(product, qty, product.list_price))
    food = sum(values["price_subtotal"] for values in lines)
    lines.append(line(preset.service_fee_product_id, 1, currency.round(food * preset.service_fee_amount)))
    untaxed = sum(values["price_subtotal"] for values in lines)
    total = sum(values["price_subtotal_incl"] for values in lines)
    qris_pm = config.payment_method_ids.filtered(lambda pm: pm.name == "QRIS (statis)")
    uuid = f"kedai-demo-{fields.Date.today().isoformat()}-1"
    env["pos.order"].sync_from_ui(
        [
            {
                "uuid": uuid,
                "name": f"Order {uuid}",
                "session_id": session.id,
                "company_id": company.id,
                "pricelist_id": config.pricelist_id.id,
                "preset_id": preset.id,
                "table_id": table.id,
                "customer_count": 2,
                "user_id": env.uid,
                "date_order": fields.Datetime.to_string(fields.Datetime.now()),
                "amount_tax": total - untaxed,
                "amount_total": total,
                "amount_paid": total,
                "amount_return": 0,
                "lines": [Command.create(values) for values in lines],
                "payment_ids": [
                    Command.create({"amount": total, "name": fields.Datetime.now(), "payment_method_id": qris_pm.id})
                ],
            }
        ]
    )
    result = session.close_session_from_ui()
    if result.get("status") is False:
        raise AssertionError(f"POS close refused: {result}")


def verify(env, company):
    currency = company.currency_id
    Product = env["product.product"]

    def same(a, b):
        return currency.compare_amounts(a, b) == 0

    purchase_total = sum(qty * cost for _uom, qty, cost in INGREDIENTS.values())
    order = env["purchase.order"].search([("company_id", "=", company.id)], limit=1)
    receipt = order.picking_ids[:1]
    bill = order.invoice_ids[:1]
    check(order.state == "purchase" and receipt.state == "done", f"purchase {order.name}, receipt {receipt.name} done")
    check(
        bill.state == "posted" and same(bill.amount_total, purchase_total),
        f"vendor bill {bill.name} posted {bill.amount_total:,.0f}",
    )

    config = env["pos.config"].search([("name", "=", CONFIG), ("company_id", "=", company.id)], limit=1)
    tables = env["restaurant.table"].search([("floor_id.pos_config_ids", "in", config.ids)])
    check(
        config.module_pos_restaurant and len(tables) == 4 and config.self_ordering_mode == "mobile",
        f"POS {config.name}: restaurant, {len(tables)} tables, QR menu ordering ({config.self_ordering_service_mode})",
    )
    session = env["pos.session"].search([("config_id", "=", config.id)], order="id desc", limit=1)
    pos = session.order_ids[:1]
    food = sum(MENU[name][0] * qty for name, qty in ORDER.items())
    service = currency.round(food * SERVICE_RATE)
    base = food + service
    pbjt = currency.round(base * company.athera_pbjt_rate / 100)
    fee_line = pos.lines.filtered(lambda line: line.product_id == config.default_preset_id.service_fee_product_id)
    check(
        pos.table_id.table_number == 1 and same(fee_line.price_subtotal, service),
        f"POS order {pos.name} at {pos.table_id.display_name}: food {food:,.0f} + service charge {service:,.0f}",
    )
    check(
        same(pos.amount_tax, pbjt) and same(pos.amount_total, base + pbjt),
        f"POS order PBJT {pos.amount_tax:,.0f}, total {pos.amount_total:,.0f}",
    )
    method = pos.payment_ids.payment_method_id
    posted = session.move_ids and all(move.state == "posted" for move in session.move_ids)
    check(method.name == "QRIS (statis)", f"POS order paid by {method.name}")
    check(session.state == "closed" and session.name != "/" and posted, f"POS session {session.name} closed")

    stock_value = 0.0
    for name, (_uom, qty, cost) in INGREDIENTS.items():
        product = Product.search([("name", "=", name), ("company_id", "=", company.id)]).with_company(company)
        used = sum(MENU[item][1].get(name, 0) * count for item, count in ORDER.items())
        left = product.qty_available
        check(
            abs(left - (qty - used)) < 1e-6,
            f"ingredient {name}: bought {qty:g}, used per BoM {used:g}, left {left:g} {product.uom_id.name}",
        )
        check(same(product.total_value, (qty - used) * cost), f"  valued {product.total_value:,.0f} (AVCO {cost:,})")
        stock_value += product.total_value
    used_cost = sum(recipe_cost(item) * count for item, count in ORDER.items())
    check(same(stock_value, purchase_total - used_cost), f"stock valuation {stock_value:,.0f}")

    day = pos.date_order.date()
    fnb = env["athera.fnb.report"]
    costs = fnb.food_cost(str(day.replace(day=1)), str(day), company.id)
    for item in MENU:
        row = next(row for row in costs["items"] if row["product"] == item)
        expected = round(recipe_cost(item) / MENU[item][0] * 100, 2)
        check(row["food_cost_pct"] == expected, f"food cost {item}: {row['cost']:,.0f} = {row['food_cost_pct']} %")
    period = costs["period"]
    check(
        same(period["sales"], base) and same(period["cogs"], used_cost),
        f"food cost {day:%Y-%m}: HPP {period['cogs']:,.0f} / jual {period['sales']:,.0f} = {period['food_cost_pct']}%",
    )
    month = fnb.pbjt_monthly(day.year, company.id)["months"][day.month - 1]
    check(
        same(month["base"], base) and same(month["tax"], pbjt),
        f"rekap PBJT {month['label']}: base {month['base']:,.0f}, tax {month['tax']:,.0f}",
    )
    payable = company.athera_pbjt_tax_id.invoice_repartition_line_ids.account_id
    balance = -sum(
        env["account.move.line"]
        .search([("account_id", "in", payable.ids), ("parent_state", "=", "posted")])
        .mapped("balance")
    )
    check(same(balance, pbjt), f"{payable.display_name} balance {balance:,.0f}")

    report = env["athera.l10n.id.report"]
    start = date(day.year, 1, 1)
    pl = report.profit_loss(str(start), str(day), company.id)
    bs = report.balance_sheet(str(day), company.id)
    revenue, net = pl["totals"]["revenue"][0], pl["totals"]["net_profit"][0]
    assets, liab_equity = bs["totals"]["total_assets"][0], bs["totals"]["total_liabilities_equity"][0]
    check(same(revenue, base) and same(net, base - used_cost), f"laba rugi: revenue {revenue:,.0f}, net {net:,.0f}")
    check(same(assets, liab_equity), f"neraca balanced {assets:,.0f}")


def main(env):
    admin = env.ref("base.user_admin")
    env = env(user=admin)
    for name in (
        "pos_restaurant",
        "pos_self_order",
        "pos_mrp",
        "purchase_stock",
        "athera_l10n_id_reports",
        "athera_fnb",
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
        purchase(env(su=True), company, today)
        pos_order(env(su=True), company)
    verify(env, company)
    env.cr.commit()
    print(f"DEMO ok company {company.name} (id {company.id}){' created' if created else ''}")


main(env)  # noqa: F821 - `env` is provided by odoo shell
